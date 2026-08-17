import os
import json
import shutil
import asyncio
import zipfile
import logging
import secrets
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger("geo_publisher")

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, Response, RedirectResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import jwt

from config.settings import (
    BASE_DIR, DEEPSEEK_API_KEY, DEEPSEEK_API_URL,
    DATA_DIR, KNOWLEDGE_DIR, CONTENTS_DIR, RECORDS_DIR,
    COOKIES_DIR, BACKUP_DIR, REJECTED_DIR, TEMPLATES_DIR, REGISTRY_PATH,
    PLATFORMS, MAX_GENERATION_ATTEMPTS, MIN_QUALITY_SCORE, save_env_key
)
from monitor import MONITOR_PLATFORMS, get_monitor_db
from monitor.scheduler import MonitorTaskScheduler
from monitor.alerter import Alerter
UPLOADS_DIR = DATA_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
from core.knowledge_base import KnowledgeBase
from core.quality_evaluator import GEOQualityEvaluator
from core.content_generator import PremiumContentGenerator, QualityBelowThreshold
from core.template_generator import TemplateGenerator
from core.auth import create_user, verify_user, list_users, delete_user

from starlette.middleware.base import BaseHTTPMiddleware

def _load_or_create_jwt_secret() -> str:
    """从环境变量读取 JWT_SECRET；未设置或过短时生成 64 位十六进制强密钥并写入 .env（保留已有键值）。"""
    secret = os.getenv("JWT_SECRET", "")
    if secret and len(secret.encode("utf-8")) >= 32:
        return secret
    new_secret = secrets.token_hex(32)  # 64 个十六进制字符 = 32 字节
    env_path = BASE_DIR / ".env"
    lines = []
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.read().strip().splitlines()
    new_lines = []
    found = False
    for line in lines:
        if line.startswith("JWT_SECRET="):
            new_lines.append(f"JWT_SECRET={new_secret}")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"JWT_SECRET={new_secret}")
    with open(env_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")
    logger.info("JWT_SECRET 未配置或强度不足，已生成强密钥并写入 .env")
    return new_secret


JWT_SECRET = _load_or_create_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 72

app = FastAPI(title="GEO Publisher Pro", version="2.0.0")

OPEN_PATHS = ["/auth/login", "/auth/page", "/favicon.ico", "/static"]


class NoCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static") or request.url.path in ("/", "/favicon.ico", "/auth/page"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path == "/":
            token = request.cookies.get("token")
            if not token:
                return RedirectResponse(url="/auth/page")
            try:
                jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            except jwt.ExpiredSignatureError:
                response = RedirectResponse(url="/auth/page")
                response.delete_cookie("token")
                return response
            except jwt.InvalidTokenError:
                return RedirectResponse(url="/auth/page")

        is_open = False
        for p in OPEN_PATHS:
            if path.startswith(p) or path == p:
                is_open = True
                break
        if is_open:
            return await call_next(request)

        token = request.cookies.get("token")
        if not token:
            return JSONResponse(status_code=401, content={"detail": "未登录"})
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            request.state.user = payload
        except jwt.ExpiredSignatureError:
            return JSONResponse(status_code=401, content={"detail": "登录已过期"})
        except jwt.InvalidTokenError:
            return JSONResponse(status_code=401, content={"detail": "无效凭证"})

        return await call_next(request)


app.add_middleware(AuthMiddleware)
app.add_middleware(NoCacheMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

web_dir = BASE_DIR / "web"
app.mount("/static", StaticFiles(directory=str(web_dir / "static")), name="static")
try:
    app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
except Exception:
    pass
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/jpg"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024

current_api_key = DEEPSEEK_API_KEY


def startup_backup():
    if not KNOWLEDGE_DIR.exists():
        return
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot_dir = BACKUP_DIR / "snapshots"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = snapshot_dir / f"startup_{timestamp}.zip"
    try:
        with zipfile.ZipFile(str(snapshot_path), 'w', zipfile.ZIP_DEFLATED) as zf:
            for json_file in KNOWLEDGE_DIR.rglob("*.json"):
                arcname = str(json_file.relative_to(KNOWLEDGE_DIR))
                zf.write(str(json_file), arcname)
            if REGISTRY_PATH.exists():
                zf.write(str(REGISTRY_PATH), "industries_registry.json")
        snapshots = sorted(snapshot_dir.glob("startup_*.zip"))
        if len(snapshots) > 30:
            for old in snapshots[:-30]:
                old.unlink(missing_ok=True)
    except Exception:
        pass


startup_backup()


def get_api_key() -> str:
    global current_api_key
    if not current_api_key:
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / ".env", override=True)
        current_api_key = os.getenv("DEEPSEEK_API_KEY", "")
    return current_api_key


def make_token(user: dict) -> str:
    payload = {
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


class UserLogin(BaseModel):
    username: str
    password: str


class UserRegister(BaseModel):
    username: str
    password: str
    display_name: str = ""


class IndustryCreate(BaseModel):
    industry_name: str
    description: str = ""
    sample_products: list = []


class ProductAdd(BaseModel):
    industry_id: str
    product: dict


class ContentGenerate(BaseModel):
    industry_id: str
    keyword: str
    platform: str = "baijiahao"
    content_type: str = "product_guide"


class PublishExecute(BaseModel):
    content_id: str
    platforms: List[str] = ["baijiahao"]
    client_id: str = None


class ClientUpsert(BaseModel):
    id: str
    name: str
    phone: str = ""
    note: str = ""
    industry_ids: list = []


class ApiKeySet(BaseModel):
    api_key: str


class MonitorTaskCreate(BaseModel):
    name: str
    industry_id: str = ""
    keywords: list = []
    brands: list = []
    platforms: list = ["deepseek", "doubao"]
    frequency: str = "daily"


class MonitorTaskUpdate(BaseModel):
    name: str = None
    keywords: list = None
    brands: list = None
    platforms: list = None
    frequency: str = None
    status: str = None


class ManufacturerAdd(BaseModel):
    industry_id: str
    manufacturer: dict


class MarketDataAdd(BaseModel):
    industry_id: str
    key: str
    value: object


class FactAdd(BaseModel):
    industry_id: str
    category: str
    data: dict


class DeleteByName(BaseModel):
    industry_id: str
    name: str


@app.get("/auth/page", response_class=HTMLResponse)
async def auth_page():
    with open(web_dir / "templates" / "login.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.post("/auth/login")
async def login(req: UserLogin):
    user, msg = verify_user(req.username, req.password)
    if not user:
        raise HTTPException(status_code=400, detail=msg)
    token = make_token(user)
    response = Response(json.dumps({"success": True, "message": msg, "user": {"username": user["username"], "role": user["role"], "display_name": user["display_name"]}}), media_type="application/json")
    response.set_cookie(key="token", value=token, httponly=True, max_age=JWT_EXPIRE_HOURS * 3600, samesite="lax")
    return response


@app.post("/auth/register")
async def register(req: UserRegister, request: Request):
    token = request.cookies.get("token")
    if not token:
        raise HTTPException(status_code=403, detail="仅管理员可注册新账号")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=403, detail="仅管理员可注册新账号")
    if payload.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可注册新账号")
    ok, msg = create_user(req.username, req.password, req.display_name, "user")
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"success": True, "message": msg}


@app.post("/auth/logout")
async def logout():
    response = Response(json.dumps({"success": True}), media_type="application/json")
    response.delete_cookie("token")
    return response


@app.get("/auth/me")
async def get_current_user(request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return {"success": True, "user": {"username": user["username"], "role": user["role"]}}


@app.get("/", response_class=HTMLResponse)
async def index():
    with open(web_dir / "templates" / "index.html", "r", encoding="utf-8") as f:
        html = f.read()
    key = get_api_key()
    if key:
        html = html.replace('● API 未配置', '● API 已配置 (' + key[:8] + '...)')
        html = html.replace('api-status offline', 'api-status online')
    return HTMLResponse(content=html)


@app.get("/favicon.ico")
async def favicon():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="4" fill="#3b82f6"/><text x="16" y="22" font-size="18" text-anchor="middle" fill="white" font-weight="bold">G</text></svg>'
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/industries")
async def get_industries():
    if REGISTRY_PATH.exists():
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"registry": []}


@app.post("/industries/create")
async def create_industry(req: IndustryCreate):
    api_key = get_api_key()
    if not api_key:
        raise HTTPException(status_code=400, detail="API Key not configured")
    try:
        tg = TemplateGenerator(api_key)
        template = tg.generate(industry_name=req.industry_name, sample_products=req.sample_products, description=req.description)
        return {"success": True, "template": template}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=f"AI模板生成失败: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@app.get("/stats")
async def get_stats():
    industries = 0
    if REGISTRY_PATH.exists():
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            reg = json.load(f)
            industries = len(reg.get("registry", []))
    products = 0
    if KNOWLEDGE_DIR.exists():
        for ind_dir in KNOWLEDGE_DIR.iterdir():
            if ind_dir.is_dir():
                pf = ind_dir / "products.json"
                if pf.exists():
                    with open(pf, "r", encoding="utf-8") as f:
                        products += len(json.load(f))
    contents = 0
    if CONTENTS_DIR.exists():
        contents = len(list(CONTENTS_DIR.glob("*.json")))
    published = 0
    if RECORDS_DIR.exists():
        rf = RECORDS_DIR / "publish_records.json"
        if rf.exists():
            with open(rf, "r", encoding="utf-8") as f:
                records = json.load(f)
                published = sum(1 for r in records if r.get("status") == "published")
    return {"success": True, "industries": industries, "products": products, "contents": contents, "published": published}


@app.get("/contents")
async def get_contents():
    contents = []
    if CONTENTS_DIR.exists():
        for cf in sorted(CONTENTS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            with open(cf, "r", encoding="utf-8") as f:
                data = json.load(f)
                contents.append({"id": cf.stem, "title": data.get("content", {}).get("title", ""), "industry_id": data.get("industry", ""), "score": data.get("evaluation", {}).get("total", 0), "grade": data.get("evaluation", {}).get("grade", "N/A"), "created_at": data.get("created_at", "")})
    return {"success": True, "contents": contents}


_executor = ThreadPoolExecutor(max_workers=2)


@app.post("/content/generate")
async def generate_content(req: ContentGenerate):
    api_key = get_api_key()
    if not api_key:
        raise HTTPException(status_code=400, detail="API Key not configured")
    REJECTED_DIR.mkdir(parents=True, exist_ok=True)
    try:
        generator = PremiumContentGenerator(api_key, req.industry_id)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(_executor, generator.generate, req.keyword, req.platform, req.content_type)
        if result.get("success"):
            content_id = "content_" + datetime.now().strftime("%Y%m%d_%H%M%S")
            result["content_id"] = content_id
            result["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cf = CONTENTS_DIR / (content_id + ".json")
            with open(cf, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        return result
    except QualityBelowThreshold as qe:
        ts_iso = datetime.now().strftime("%Y%m%dT%H%M%S")
        rejected_record = {
            "status": "below_quality",
            "score": qe.score,
            "min_score": qe.min_score,
            "attempts": qe.attempts,
            "reason": qe.reason,
            "weak_dimensions": qe.weak_dimensions,
            "industry_id": qe.industry,
            "keyword": qe.keyword,
            "platform": qe.platform,
            "content_type": req.content_type,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "timestamp": ts_iso,
            "best_evaluation": qe.best_evaluation,
        }
        try:
            rfp = REJECTED_DIR / f"{ts_iso}.json"
            with open(rfp, "w", encoding="utf-8") as f:
                json.dump(rejected_record, f, ensure_ascii=False, indent=2)
            rejected_record["rejected_path"] = str(rfp)
        except Exception as write_err:
            logger.exception("写入 rejected drafts 失败: %s", write_err)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "status": "below_quality",
                "score": qe.score,
                "min_score": qe.min_score,
                "attempts": qe.attempts,
                "reason": qe.reason,
                "weak_dimensions": qe.weak_dimensions,
                "industry_id": qe.industry,
                "keyword": qe.keyword,
                "platform": qe.platform,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"内容生成失败: {str(e)}")



@app.delete("/content/{content_id}")
async def delete_content(content_id: str):
    cf = CONTENTS_DIR / (content_id + ".json")
    if not cf.exists():
        raise HTTPException(status_code=404, detail="Content not found")
    cf.unlink()
    return {"success": True, "message": "Content deleted"}


@app.get("/content/{content_id}/html")
async def get_content_html(content_id: str, theme: str = "wechat"):
    """Get HTML preview of a generated article."""
    cf = CONTENTS_DIR / (content_id + ".json")
    if not cf.exists():
        raise HTTPException(status_code=404, detail="Content not found")
    
    with open(cf, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    if not data.get("success"):
        raise HTTPException(status_code=400, detail="Content generation failed")
    
    content_data = data.get("content", {})
    
    try:
        from core.templates import ArticleTemplate
        html = ArticleTemplate.render_article(content_data, theme=theme)
        return {"success": True, "html": html, "theme": theme}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"HTML generation failed: {str(e)}")


def _resolve_image_placeholders(body: str, industry_id: str) -> str:
    if "IMAGE_PLACEHOLDER" not in body:
        return body
    import re as _re
    kb = KnowledgeBase(industry_id)
    all_images = []
    for p in kb.products:
        for img in p.get("images", []):
            all_images.append(img)
    if not all_images:
        return body
    placeholders = _re.findall(r'IMAGE_PLACEHOLDER_(\d+)', body)
    for ph_num in placeholders:
        idx = int(ph_num) - 1
        if 0 <= idx < len(all_images):
            img_url = all_images[idx].get("url", "")
            body = body.replace(f"IMAGE_PLACEHOLDER_{ph_num}", img_url)
    remaining = _re.findall(r'IMAGE_PLACEHOLDER_\d+', body)
    for rem in remaining:
        body = body.replace(rem, "")
    return body


@app.post("/publish/execute")
async def execute_publish(req: PublishExecute):
    cf = CONTENTS_DIR / (req.content_id + ".json")
    if not cf.exists():
        raise HTTPException(status_code=404, detail="Content not found")
    with open(cf, "r", encoding="utf-8") as f:
        content_data = json.load(f)
    results = []
    title = content_data.get("content", {}).get("title", "")
    body = content_data.get("content", {}).get("full_text", content_data.get("content", {}).get("content", ""))
    keywords = content_data.get("content", {}).get("keywords", [])
    for platform in req.platforms:
        try:
            if platform == "baijiahao":
                from publishers.baijiahao import BaijiahaoPublisher
                resolved_body = _resolve_image_placeholders(body, content_data.get("industry", ""))
                publisher = BaijiahaoPublisher(client_id=req.client_id)
                pub_result = await asyncio.to_thread(publisher.publish, title=title, content=resolved_body, tags=keywords)
                status = pub_result.get("status", "failed")
                record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": status, "url": pub_result.get("url", ""), "message": pub_result.get("message", ""), "error": str(pub_result.get("message", "")) if status != "published" else "", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            elif platform == "sohu":
                from publishers.sohu import SohuPublisher
                resolved_body = _resolve_image_placeholders(body, content_data.get("industry", ""))
                publisher = SohuPublisher(headless=True, client_id=req.client_id)
                pub_result = await asyncio.to_thread(publisher.publish, title=title, content=resolved_body, tags=keywords)
                status = pub_result.get("status", "failed")
                record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": status, "url": pub_result.get("url", ""), "message": pub_result.get("message", ""), "error": str(pub_result.get("message", "")) if status != "published" else "", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            elif platform == "cnblogs":
                from publishers.cnblogs import CnblogsPublisher
                resolved_body = _resolve_image_placeholders(body, content_data.get("industry", ""))
                publisher = CnblogsPublisher(client_id=req.client_id)
                pub_result = await asyncio.to_thread(publisher.publish, title=title, content=resolved_body, tags=keywords)
                status = pub_result.get("status", "failed")
                record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": status, "url": pub_result.get("url", ""), "message": pub_result.get("message", ""), "error": str(pub_result.get("message", "")) if status != "published" else "", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            elif platform == "csdn":
                from publishers.csdn import CsdnPublisher
                resolved_body = _resolve_image_placeholders(body, content_data.get("industry", ""))
                publisher = CsdnPublisher(client_id=req.client_id)
                pub_result = await asyncio.to_thread(publisher.publish, title=title, content=resolved_body, tags=keywords)
                status = pub_result.get("status", "failed")
                record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": status, "url": pub_result.get("url", ""), "message": pub_result.get("message", ""), "error": str(pub_result.get("message", "")) if status != "published" else "", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            else:
                record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": "pending", "message": f"{platform} publisher not implemented yet", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        except Exception as e:
            record = {"content_id": req.content_id, "platform": platform, "title": title, "industry_id": content_data.get("industry", ""), "client_id": req.client_id, "status": "failed", "error": str(e), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        results.append(record)
    rf = RECORDS_DIR / "publish_records.json"
    existing = []
    if rf.exists():
        with open(rf, "r", encoding="utf-8") as f:
            existing = json.load(f)
    existing.extend(results)
    with open(rf, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    return {"success": True, "results": results}


@app.get("/publish/records")
async def get_publish_records():
    rf = RECORDS_DIR / "publish_records.json"
    if rf.exists():
        with open(rf, "r", encoding="utf-8") as f:
            records = json.load(f)
        return {"success": True, "records": records, "total": len(records)}
    return {"success": True, "records": [], "total": 0}


@app.delete("/publish/records/{index}")
async def delete_publish_record(index: int):
    rf = RECORDS_DIR / "publish_records.json"
    if not rf.exists():
        raise HTTPException(status_code=404, detail="No records")
    with open(rf, "r", encoding="utf-8") as f:
        records = json.load(f)
    if index < 0 or index >= len(records):
        raise HTTPException(status_code=404, detail="Record index out of range")
    removed = records.pop(index)
    with open(rf, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    return {"success": True, "removed_title": removed.get("title", ""), "remaining": len(records)}


@app.post("/publish/records/clear_failed")
async def clear_failed_publish_records():
    rf = RECORDS_DIR / "publish_records.json"
    if not rf.exists():
        return {"success": True, "removed": 0, "remaining": 0}
    with open(rf, "r", encoding="utf-8") as f:
        records = json.load(f)
    kept = [r for r in records if r.get("status") not in ("failed", "login_required")]
    removed = len(records) - len(kept)
    with open(rf, "w", encoding="utf-8") as f:
        json.dump(kept, f, ensure_ascii=False, indent=2)
    return {"success": True, "removed": removed, "remaining": len(kept)}


# ==================== 多账号矩阵：账号管理 API ====================

def get_account_manager():
    """延迟导入 AccountManager（由 core/account_manager.py 提供）。"""
    from core.account_manager import AccountManager
    return AccountManager()


@app.get("/accounts/matrix")
async def get_accounts_matrix():
    """账号矩阵：客户 × 平台的账号状态总览。"""
    try:
        am = get_account_manager()
        matrix = await asyncio.to_thread(am.matrix)
        return {"success": True, "matrix": matrix, "platforms_order": list(PLATFORMS.keys())}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取账号矩阵失败: {str(e)}")


@app.post("/accounts/clients")
async def upsert_client(req: ClientUpsert):
    """创建或更新客户（upsert）。"""
    try:
        am = get_account_manager()
        result = am.upsert_client(req.dict())
        if isinstance(result, dict):
            return {"success": True, **result}
        return {"success": True, "client": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"保存客户失败: {str(e)}")


@app.delete("/accounts/clients/{client_id}")
async def delete_client(client_id: str):
    """删除客户及其名下账号配置。"""
    try:
        am = get_account_manager()
        result = am.delete_client(client_id)
        if result is False:
            raise HTTPException(status_code=404, detail="Client not found")
        return {"success": True, "client_id": client_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"删除客户失败: {str(e)}")


@app.put("/accounts/clients/{client_id}/accounts/{platform}")
async def set_client_account(client_id: str, platform: str, account: dict):
    """设置客户在某平台的账号信息（username/phone/token/blogname/note 等）。"""
    try:
        am = get_account_manager()
        result = am.set_account(client_id, platform, account)
        if isinstance(result, dict):
            return {"success": True, **result}
        return {"success": True, "client_id": client_id, "platform": platform}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"保存账号失败: {str(e)}")


@app.delete("/accounts/clients/{client_id}/accounts/{platform}")
async def remove_client_account(client_id: str, platform: str):
    """移除客户在某平台的账号。"""
    try:
        am = get_account_manager()
        result = am.remove_account(client_id, platform)
        if result is False:
            raise HTTPException(status_code=404, detail="Account not found")
        return {"success": True, "client_id": client_id, "platform": platform}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"移除账号失败: {str(e)}")


@app.get("/accounts/check/{client_id}/{platform}")
async def check_account_status(client_id: str, platform: str):
    """实时检测客户在某平台的 cookies/登录状态。"""
    try:
        am = get_account_manager()
        status = await asyncio.to_thread(am.check_status, client_id, platform)
        if isinstance(status, dict):
            return {"success": True, "client_id": client_id, "platform": platform, **status}
        return {"success": True, "client_id": client_id, "platform": platform, "status": status}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"状态检测失败: {str(e)}")


@app.get("/knowledge/{industry_id}/products")
async def get_products(industry_id: str):
    kb = KnowledgeBase(industry_id)
    return {"success": True, "products": kb.products}


@app.post("/knowledge/add_product")
async def add_product(req: ProductAdd):
    kb = KnowledgeBase(req.industry_id)
    success = kb.add_product(req.product)
    return {"success": success}


@app.post("/knowledge/delete_product")
async def delete_product(req: DeleteByName):
    kb = KnowledgeBase(req.industry_id)
    success = kb.delete_product(req.name)
    return {"success": success}


@app.post("/knowledge/{industry_id}/products/{product_name}/upload-image")
async def upload_product_image(industry_id: str, product_name: str, file: UploadFile = File(...), image_type: str = Form("product_main"), description: str = Form("")):
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Only jpg/png images allowed")
    content = await file.read()
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(content))
        if img.width > 1280 or img.height > 720:
            img.thumbnail((1280, 720), Image.LANCZOS)
            buf = io.BytesIO()
            fmt = img.format or "JPEG"
            if fmt == "PNG" and img.mode in ("RGBA", "LA"):
                img.save(buf, format="PNG", quality=85)
            else:
                img = img.convert("RGB")
                img.save(buf, format="JPEG", quality=85)
            content = buf.getvalue()
    except Exception:
        pass
    upload_dir = UPLOADS_DIR / industry_id / product_name.replace("/", "_").replace("\\", "_")
    upload_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ext = Path(file.filename or "image.jpg").suffix or ".jpg"
    if ext.lower() not in (".jpg", ".jpeg", ".png"):
        ext = ".jpg"
    filename = f"{image_type}_{timestamp}{ext}"
    file_path = upload_dir / filename
    with open(str(file_path), "wb") as f:
        f.write(content)
    image_url = f"/uploads/{industry_id}/{product_name.replace('/', '_').replace(chr(92), '_')}/{filename}"
    image_data = {"type": image_type, "url": image_url, "description": description or file.filename}
    kb = KnowledgeBase(industry_id)
    success = kb.add_product_image(product_name, image_data)
    if not success:
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=404, detail="Product not found")
    return {"success": True, "image": image_data}


@app.get("/knowledge/{industry_id}/products/{product_name}/images")
async def get_product_images(industry_id: str, product_name: str):
    kb = KnowledgeBase(industry_id)
    images = kb.get_product_images(product_name)
    return {"success": True, "images": images}


@app.delete("/knowledge/{industry_id}/products/{product_name}/images")
async def delete_product_image_api(industry_id: str, product_name: str, image_url: str):
    kb = KnowledgeBase(industry_id)
    success = kb.delete_product_image(product_name, image_url)
    if success:
        if image_url.startswith("/uploads/"):
            rel_path = image_url[len("/uploads/"):]
            file_path = UPLOADS_DIR / rel_path
            if file_path.exists():
                file_path.unlink(missing_ok=True)
    return {"success": success}


@app.get("/knowledge/{industry_id}/manufacturers")
async def get_manufacturers(industry_id: str):
    kb = KnowledgeBase(industry_id)
    return {"success": True, "manufacturers": kb.manufacturers}


@app.post("/knowledge/add_manufacturer")
async def add_manufacturer(req: ManufacturerAdd):
    kb = KnowledgeBase(req.industry_id)
    success = kb.add_manufacturer(req.manufacturer)
    return {"success": success}


@app.post("/knowledge/delete_manufacturer")
async def delete_manufacturer(req: DeleteByName):
    kb = KnowledgeBase(req.industry_id)
    success = kb.delete_manufacturer(req.name)
    return {"success": success}


@app.get("/knowledge/{industry_id}/market_data")
async def get_market_data(industry_id: str):
    kb = KnowledgeBase(industry_id)
    return {"success": True, "market_data": kb.market_data}


@app.post("/knowledge/add_market_data")
async def add_market_data(req: MarketDataAdd):
    kb = KnowledgeBase(req.industry_id)
    success = kb.add_market_data(req.key, req.value)
    return {"success": success}


@app.post("/knowledge/delete_market_data")
async def delete_market_data(req: DeleteByName):
    kb = KnowledgeBase(req.industry_id)
    success = kb.delete_market_data(req.name)
    return {"success": success}


@app.get("/knowledge/{industry_id}/facts")
async def get_facts(industry_id: str):
    kb = KnowledgeBase(industry_id)
    return {"success": True, "facts": kb.facts}


@app.post("/knowledge/add_fact")
async def add_fact(req: FactAdd):
    kb = KnowledgeBase(req.industry_id)
    success = kb.add_fact(req.category, req.data)
    return {"success": success}


@app.post("/knowledge/delete_fact")
async def delete_fact(req: DeleteByName):
    kb = KnowledgeBase(req.industry_id)
    success = kb.delete_fact(req.name)
    return {"success": success}


@app.get("/knowledge/{industry_id}/full")
async def get_full_knowledge(industry_id: str):
    kb = KnowledgeBase(industry_id)
    return {
        "success": True,
        "industry_id": industry_id,
        "products": kb.products,
        "manufacturers": kb.manufacturers,
        "market_data": kb.market_data,
        "facts": kb.facts,
        "template": kb.template
    }


@app.post("/knowledge/{industry_id}/save_all")
async def save_all_knowledge(industry_id: str):
    kb = KnowledgeBase(industry_id)
    kb.save_all()
    return {"success": True, "message": "All knowledge data saved."}


@app.post("/knowledge/{industry_id}/restore_backup")
async def restore_backup(industry_id: str, filename: str = ""):
    kb = KnowledgeBase(industry_id)
    if filename:
        restored = kb._restore_from_backup(filename)
        if not restored:
            raise HTTPException(status_code=404, detail="Backup not found or empty")
        return {"success": True, "message": f"Restored {filename} from backup"}
    restored_files = []
    for fn in ["products.json", "manufacturers.json", "market_data.json", "facts.json"]:
        if kb._restore_from_backup(fn):
            restored_files.append(fn)
    if not restored_files:
        raise HTTPException(status_code=404, detail="No backups available")
    return {"success": True, "message": f"Restored: {', '.join(restored_files)}", "restored_files": restored_files}


@app.get("/knowledge/{industry_id}/backups")
async def list_backups(industry_id: str):
    backup_dir = BACKUP_DIR / industry_id
    if not backup_dir.exists():
        return {"success": True, "backups": []}
    backups = []
    for f in sorted(backup_dir.iterdir(), reverse=True):
        if f.is_file():
            backups.append({"filename": f.name, "size": f.stat().st_size, "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()})
    return {"success": True, "backups": backups}


@app.get("/data/export")
async def export_all_data():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot_dir = BACKUP_DIR / "snapshots"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = snapshot_dir / f"manual_export_{timestamp}.zip"
    try:
        with zipfile.ZipFile(str(snapshot_path), 'w', zipfile.ZIP_DEFLATED) as zf:
            for json_file in DATA_DIR.rglob("*.json"):
                if "backups" in str(json_file):
                    continue
                arcname = str(json_file.relative_to(DATA_DIR))
                zf.write(str(json_file), arcname)
            if REGISTRY_PATH.exists():
                zf.write(str(REGISTRY_PATH), "_registry/industries_registry.json")
        return {"success": True, "message": f"Data exported to {snapshot_path}", "path": str(snapshot_path), "size": snapshot_path.stat().st_size}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


@app.get("/data/download")
async def download_export():
    snapshot_dir = BACKUP_DIR / "snapshots"
    if not snapshot_dir.exists():
        raise HTTPException(status_code=404, detail="No exports available")
    exports = sorted(snapshot_dir.glob("manual_export_*.zip"), reverse=True)
    if not exports:
        exports = sorted(snapshot_dir.glob("startup_*.zip"), reverse=True)
    if not exports:
        raise HTTPException(status_code=404, detail="No exports available")
    latest = exports[0]
    from fastapi.responses import FileResponse
    return FileResponse(str(latest), filename=latest.name, media_type="application/zip")


def _safe_extract_target(base_dir: Path, relative: str) -> Path:
    """校验解压目标路径，防止 zip slip 路径穿越。"""
    target = (base_dir / relative).resolve()
    base_resolved = base_dir.resolve()
    if target != base_resolved and base_resolved not in target.parents:
        raise HTTPException(status_code=400, detail=f"非法的压缩包路径: {relative}")
    return target


@app.post("/data/import_zip")
async def import_data_zip(request: Request):
    content_type = request.headers.get("content-type", "")
    body = await request.body()
    if len(body) < 100:
        raise HTTPException(status_code=400, detail="File too small")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    import_tmp = BACKUP_DIR / f"import_{timestamp}"
    import_tmp.mkdir(parents=True, exist_ok=True)
    zip_path = import_tmp / "upload.zip"
    zip_path.write_bytes(body)
    try:
        with zipfile.ZipFile(str(zip_path), 'r') as zf:
            for name in zf.namelist():
                if name.startswith("knowledge/"):
                    target = _safe_extract_target(KNOWLEDGE_DIR, name.replace("knowledge/", "", 1))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(str(target), 'wb') as dst:
                        dst.write(src.read())
                elif name.startswith("_registry/"):
                    target = REGISTRY_PATH
                    with zf.open(name) as src, open(str(target), 'wb') as dst:
                        dst.write(src.read())
                elif name.startswith("contents/"):
                    target = _safe_extract_target(CONTENTS_DIR, name.replace("contents/", "", 1))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(str(target), 'wb') as dst:
                        dst.write(src.read())
                elif name.startswith("records/"):
                    target = _safe_extract_target(RECORDS_DIR, name.replace("records/", "", 1))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(str(target), 'wb') as dst:
                        dst.write(src.read())
        shutil.rmtree(str(import_tmp), ignore_errors=True)
        return {"success": True, "message": "Data imported successfully. Please restart service to take effect."}
    except zipfile.BadZipFile:
        shutil.rmtree(str(import_tmp), ignore_errors=True)
        raise HTTPException(status_code=400, detail="Invalid zip file")
    except HTTPException:
        shutil.rmtree(str(import_tmp), ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(str(import_tmp), ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


@app.post("/settings/apikey")
async def set_apikey(req: ApiKeySet):
    global current_api_key
    current_api_key = req.api_key
    save_env_key(req.api_key)
    return {"success": True, "message": "API Key saved and activated immediately."}


@app.get("/settings")
async def get_settings():
    key = get_api_key()
    return {"api_key_configured": bool(key), "api_key_prefix": key[:8] + "..." if key else "", "platforms": {k: v["name"] for k, v in PLATFORMS.items()}}


_monitor_scheduler = None
_alerter = Alerter()


def get_scheduler() -> MonitorTaskScheduler:
    global _monitor_scheduler
    if _monitor_scheduler is None:
        _monitor_scheduler = MonitorTaskScheduler()
    return _monitor_scheduler


@app.on_event("startup")
async def startup_event():
    """服务启动时启动监测调度器；任何失败只记日志，不影响服务启动。"""
    try:
        scheduler = get_scheduler()
        start_fn = getattr(scheduler, "start", None)
        if start_fn is None:
            logger.info("监测调度器暂无 start() 方法，跳过启动")
            return
        result = start_fn()
        if asyncio.iscoroutine(result):
            await result
        logger.info("监测调度器已启动")
    except Exception as e:
        logger.exception("监测调度器启动失败（已忽略，不影响服务）: %s", e)


@app.get("/monitor/page", response_class=HTMLResponse)
async def monitor_page():
    monitor_html = web_dir / "templates" / "monitor.html"
    if monitor_html.exists():
        with open(monitor_html, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    raise HTTPException(status_code=404, detail="Monitor page not found")


@app.get("/monitor/platforms")
async def get_monitor_platforms():
    return {"platforms": MONITOR_PLATFORMS}


@app.post("/monitor/tasks")
async def create_monitor_task(req: MonitorTaskCreate):
    scheduler = get_scheduler()
    task_id = await scheduler.create_task(req.dict())
    return {"success": True, "task_id": task_id}


@app.get("/monitor/tasks")
async def list_monitor_tasks():
    scheduler = get_scheduler()
    tasks = scheduler.list_tasks()
    return {"success": True, "tasks": tasks}


@app.post("/monitor/tasks/{task_id}/run")
async def run_monitor_task(task_id: str):
    scheduler = get_scheduler()
    result = await scheduler.run_task(task_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "Failed"))
    return result


@app.get("/monitor/tasks/{task_id}/results")
async def get_monitor_results(
    task_id: str,
    start_date: str = None,
    end_date: str = None,
    platform: str = None,
    limit: int = 200,
):
    scheduler = get_scheduler()
    results = scheduler.get_results(task_id, start_date, end_date, platform, limit)
    return {"success": True, "results": results, "count": len(results)}


@app.put("/monitor/tasks/{task_id}")
async def update_monitor_task(task_id: str, req: MonitorTaskUpdate):
    scheduler = get_scheduler()
    updates = {k: v for k, v in req.dict().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    ok = scheduler.update_task(task_id, updates)
    return {"success": ok}


@app.delete("/monitor/tasks/{task_id}")
async def delete_monitor_task(task_id: str):
    scheduler = get_scheduler()
    ok = scheduler.delete_task(task_id)
    return {"success": ok}


@app.get("/monitor/dashboard")
async def get_monitor_dashboard(platform: str = None):
    scheduler = get_scheduler()
    data = scheduler.get_dashboard()
    # 平台筛选：如果指定了平台，过滤相关数据
    if platform and platform != "all":
        if "overall" in data and "platforms" in data["overall"]:
            data["overall"]["platforms"] = [
                p for p in data["overall"]["platforms"] if p["name"] == platform
            ]
        if "recent_results" in data:
            data["recent_results"] = [
                r for r in data["recent_results"] if r.get("platform") == platform
            ]
    return {"success": True, **data}


@app.get("/monitor/alerts")
async def get_monitor_alerts(is_read: int = None):
    alerts = _alerter.get_alerts(is_read)
    return {"success": True, "alerts": alerts}


@app.post("/monitor/alerts/{alert_id}/read")
async def mark_alert_read(alert_id: int):
    ok = _alerter.mark_alert_read(alert_id)
    return {"success": ok}


# ==================== 新监测分析页面 ====================

@app.get("/monitor/distillation", response_class=HTMLResponse)
async def monitor_distillation_page():
    with open(web_dir / "templates" / "monitor-distillation.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/monitor/exposure", response_class=HTMLResponse)
async def monitor_exposure_page():
    with open(web_dir / "templates" / "monitor-exposure.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/monitor/sentiment", response_class=HTMLResponse)
async def monitor_sentiment_page():
    with open(web_dir / "templates" / "monitor-sentiment.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/monitor/rankings", response_class=HTMLResponse)
async def monitor_rankings_page():
    with open(web_dir / "templates" / "monitor-rankings.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


# ==================== 新监测分析 API ====================

@app.get("/monitor/api/distillation")
async def monitor_api_distillation(
    platform: str = None,
    keyword: str = None,
    start_date: str = None,
    end_date: str = None,
    limit: int = 500,
):
    conn = get_monitor_db()
    try:
        query = "SELECT * FROM monitor_distillation_words WHERE 1=1"
        params: list = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        if keyword:
            query += " AND keyword = ?"
            params.append(keyword)
        if start_date:
            query += " AND first_seen >= ?"
            params.append(start_date)
        if end_date:
            query += " AND last_seen <= ?"
            params.append(end_date + "T23:59:59")
        query += " ORDER BY mention_count DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        items = [dict(r) for r in rows]

        # 汇总统计
        total_distillations = conn.execute("SELECT COUNT(*) as cnt FROM monitor_distillation_words").fetchone()["cnt"]
        total_mentions = conn.execute("SELECT COALESCE(SUM(mention_count), 0) as s FROM monitor_distillation_words").fetchone()["s"]
        unique_keywords = conn.execute("SELECT COUNT(DISTINCT keyword) as cnt FROM monitor_distillation_words").fetchone()["cnt"]
        active_platforms = conn.execute("SELECT COUNT(DISTINCT platform) as cnt FROM monitor_distillation_words").fetchone()["cnt"]

        # 趋势（近30天）
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        trend_rows = conn.execute(
            """SELECT date(first_seen) as dt, COUNT(*) as cnt
               FROM monitor_distillation_words WHERE first_seen >= ?
               GROUP BY dt ORDER BY dt""",
            (thirty_days_ago,),
        ).fetchall()
        trend = [{"date": r["dt"], "count": r["cnt"]} for r in trend_rows]

        # 关键词列表
        kw_rows = conn.execute("SELECT DISTINCT keyword FROM monitor_distillation_words ORDER BY keyword").fetchall()
        keywords = [r["keyword"] for r in kw_rows]

        return {
            "success": True,
            "items": items,
            "total_distillations": total_distillations,
            "total_mentions": total_mentions,
            "unique_keywords": unique_keywords,
            "active_platforms": active_platforms,
            "trend": trend,
            "keywords": keywords,
        }
    finally:
        conn.close()


@app.get("/monitor/api/exposure")
async def monitor_api_exposure(
    platform: str = None,
    brand: str = None,
    start_date: str = None,
    end_date: str = None,
    limit: int = 500,
):
    conn = get_monitor_db()
    try:
        query = "SELECT * FROM monitor_exposure_stats WHERE 1=1"
        params: list = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        if brand:
            query += " AND brand = ?"
            params.append(brand)
        if start_date:
            query += " AND search_time >= ?"
            params.append(start_date)
        if end_date:
            query += " AND search_time <= ?"
            params.append(end_date + "T23:59:59")
        query += " ORDER BY search_time DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        items = [dict(r) for r in rows]

        # 汇总统计
        total_row = conn.execute(
            "SELECT COALESCE(SUM(phone_exposure), 0) as phone, COALESCE(SUM(website_exposure), 0) as website FROM monitor_exposure_stats"
        ).fetchone()
        total_phone = total_row["phone"]
        total_website = total_row["website"]

        # 日均曝光
        days_row = conn.execute(
            "SELECT COUNT(DISTINCT date(search_time)) as days FROM monitor_exposure_stats"
        ).fetchone()
        days = max(days_row["days"], 1)
        avg_daily = round((total_phone + total_website) / days, 1)

        # 趋势（近30天）
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        trend_rows = conn.execute(
            """SELECT date(search_time) as dt,
                 SUM(phone_exposure) as phone, SUM(website_exposure) as website
               FROM monitor_exposure_stats WHERE search_time >= ?
               GROUP BY dt ORDER BY dt""",
            (thirty_days_ago,),
        ).fetchall()
        trend = [{"date": r["dt"], "phone": r["phone"], "website": r["website"]} for r in trend_rows]

        # 平台分布
        platform_rows = conn.execute(
            """SELECT platform, SUM(phone_exposure) as phone, SUM(website_exposure) as website
               FROM monitor_exposure_stats GROUP BY platform"""
        ).fetchall()
        platform_breakdown = [{"platform": r["platform"], "phone": r["phone"], "website": r["website"]} for r in platform_rows]

        # 品牌列表
        brand_rows = conn.execute("SELECT DISTINCT brand FROM monitor_exposure_stats ORDER BY brand").fetchall()
        brands = [r["brand"] for r in brand_rows]

        return {
            "success": True,
            "items": items,
            "total_phone": total_phone,
            "total_website": total_website,
            "avg_daily": avg_daily,
            "trend": trend,
            "platform_breakdown": platform_breakdown,
            "brands": brands,
        }
    finally:
        conn.close()


@app.get("/monitor/api/sentiment")
async def monitor_api_sentiment(
    platform: str = None,
    sentiment: str = None,
    start_date: str = None,
    end_date: str = None,
    limit: int = 500,
):
    conn = get_monitor_db()
    try:
        query = "SELECT * FROM monitor_sentiment WHERE 1=1"
        params: list = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        if sentiment:
            query += " AND sentiment = ?"
            params.append(sentiment)
        if start_date:
            query += " AND search_time >= ?"
            params.append(start_date)
        if end_date:
            query += " AND search_time <= ?"
            params.append(end_date + "T23:59:59")
        query += " ORDER BY search_time DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        items = [dict(r) for r in rows]

        # 情感分布
        sent_rows = conn.execute(
            "SELECT sentiment, COUNT(*) as cnt FROM monitor_sentiment GROUP BY sentiment"
        ).fetchall()
        sent_dist = {r["sentiment"]: r["cnt"] for r in sent_rows}
        positive_count = sent_dist.get("positive", 0)
        neutral_count = sent_dist.get("neutral", 0)
        negative_count = sent_dist.get("negative", 0)
        total = max(positive_count + neutral_count + negative_count, 1)
        positive_ratio = round((positive_count / total) * 100, 1)

        # 情感趋势（近30天）
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        trend_rows = conn.execute(
            """SELECT date(search_time) as dt,
                 SUM(CASE WHEN sentiment='positive' THEN 1 ELSE 0 END) as positive,
                 SUM(CASE WHEN sentiment='neutral' THEN 1 ELSE 0 END) as neutral,
                 SUM(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) as negative
               FROM monitor_sentiment WHERE search_time >= ?
               GROUP BY dt ORDER BY dt""",
            (thirty_days_ago,),
        ).fetchall()
        trend = [{"date": r["dt"], "positive": r["positive"], "neutral": r["neutral"], "negative": r["negative"]} for r in trend_rows]

        # 平台情感对比
        platform_rows = conn.execute(
            """SELECT platform,
                 SUM(CASE WHEN sentiment='positive' THEN 1 ELSE 0 END) as positive,
                 SUM(CASE WHEN sentiment='neutral' THEN 1 ELSE 0 END) as neutral,
                 SUM(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) as negative
               FROM monitor_sentiment GROUP BY platform"""
        ).fetchall()
        platform_comparison = [
            {"platform": r["platform"], "positive": r["positive"], "neutral": r["neutral"], "negative": r["negative"]}
            for r in platform_rows
        ]

        return {
            "success": True,
            "items": items,
            "positive_count": positive_count,
            "neutral_count": neutral_count,
            "negative_count": negative_count,
            "positive_ratio": positive_ratio,
            "trend": trend,
            "platform_comparison": platform_comparison,
        }
    finally:
        conn.close()


@app.get("/monitor/api/rankings")
async def monitor_api_rankings(
    platform: str = None,
    brand: str = None,
    start_date: str = None,
    end_date: str = None,
    limit: int = 500,
):
    conn = get_monitor_db()
    try:
        query = "SELECT * FROM monitor_top_rankings WHERE 1=1"
        params: list = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        if brand:
            query += " AND brand = ?"
            params.append(brand)
        if start_date:
            query += " AND search_time >= ?"
            params.append(start_date)
        if end_date:
            query += " AND search_time <= ?"
            params.append(end_date + "T23:59:59")
        query += " ORDER BY search_time DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        items = [dict(r) for r in rows]

        # 汇总统计
        top_row = conn.execute(
            """SELECT SUM(top1) as top1, SUM(top5) as top5, SUM(top10) as top10, SUM(top20) as top20
               FROM monitor_top_rankings"""
        ).fetchone()
        top1_count = top_row["top1"] or 0
        top5_count = top_row["top5"] or 0
        top10_count = top_row["top10"] or 0
        top20_count = top_row["top20"] or 0

        # 分布
        dist_row = conn.execute(
            """SELECT SUM(top1) as top1, SUM(top2) as top2, SUM(top3) as top3,
                 SUM(top4) as top4, SUM(top5) as top5, SUM(top10) as top10, SUM(top20) as top20
               FROM monitor_top_rankings"""
        ).fetchone()
        distribution = {
            "top1": dist_row["top1"] or 0, "top2": dist_row["top2"] or 0,
            "top3": dist_row["top3"] or 0, "top4": dist_row["top4"] or 0,
            "top5": dist_row["top5"] or 0, "top10": dist_row["top10"] or 0,
            "top20": dist_row["top20"] or 0,
        }

        # 趋势（近30天）
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        trend_rows = conn.execute(
            """SELECT date(search_time) as dt,
                 SUM(top1) as top1, SUM(top5) as top5, SUM(top10) as top10, SUM(top20) as top20
               FROM monitor_top_rankings WHERE search_time >= ?
               GROUP BY dt ORDER BY dt""",
            (thirty_days_ago,),
        ).fetchall()
        trend = [{"date": r["dt"], "top1": r["top1"], "top5": r["top5"], "top10": r["top10"], "top20": r["top20"]} for r in trend_rows]

        # 平台排名对比
        platform_rows = conn.execute(
            """SELECT platform, SUM(top1) as top1, SUM(top5) as top5, SUM(top10) as top10
               FROM monitor_top_rankings GROUP BY platform"""
        ).fetchall()
        platform_comparison = [
            {"platform": r["platform"], "top1": r["top1"], "top5": r["top5"], "top10": r["top10"]}
            for r in platform_rows
        ]

        # 品牌列表
        brand_rows = conn.execute("SELECT DISTINCT brand FROM monitor_top_rankings ORDER BY brand").fetchall()
        brands = [r["brand"] for r in brand_rows]

        return {
            "success": True,
            "items": items,
            "top1_count": top1_count,
            "top5_count": top5_count,
            "top10_count": top10_count,
            "top20_count": top20_count,
            "distribution": distribution,
            "trend": trend,
            "platform_comparison": platform_comparison,
            "brands": brands,
        }
    finally:
        conn.close()


@app.get("/monitor/api/export")
async def monitor_api_export(
    format: str = "csv",
    range: str = "current",
    platform: str = None,
    start_date: str = None,
    end_date: str = None,
):
    """导出监测数据为 CSV 或 JSON。"""
    import csv as csv_mod
    import io

    conn = get_monitor_db()
    try:
        # 构建查询
        query = "SELECT * FROM monitor_results WHERE 1=1"
        params: list = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        if start_date:
            query += " AND search_time >= ?"
            params.append(start_date)
        if end_date:
            query += " AND search_time <= ?"
            params.append(end_date + "T23:59:59")
        query += " ORDER BY search_time DESC"
        if range == "current":
            query += " LIMIT 1000"
        rows = conn.execute(query, params).fetchall()
        items = [dict(r) for r in rows]

        if format == "json":
            return JSONResponse(content={"success": True, "data": items})

        # CSV 格式
        output = io.StringIO()
        if items:
            writer = csv_mod.DictWriter(output, fieldnames=items[0].keys())
            writer.writeheader()
            writer.writerows(items)
        else:
            output.write("暂无数据\n")

        filename = f"monitor_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            content=output.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        conn.close()


@app.post("/monitor/api/share")
async def monitor_api_share(request: Request):
    """生成分享链接（含签名）。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    platform = body.get("platform", "all")

    conn = get_monitor_db()
    try:
        # 查找活跃任务
        task_row = conn.execute(
            "SELECT id FROM monitor_tasks WHERE status = 'active' LIMIT 1"
        ).fetchone()
        if not task_row:
            raise HTTPException(status_code=400, detail="暂无活跃监测任务")
        task_id = task_row["id"]

        # 生成或获取签名
        existing = conn.execute(
            "SELECT sign FROM monitor_share_signs WHERE task_id = ?", (task_id,)
        ).fetchone()
        if existing:
            sign = existing["sign"]
        else:
            sign = secrets.token_hex(16)
            conn.execute(
                "INSERT INTO monitor_share_signs (task_id, sign, created_at) VALUES (?, ?, ?)",
                (task_id, sign, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            conn.commit()

        share_url = f"{request.base_url}monitor/share/{sign}?platform={platform}"
        return {"success": True, "share_url": share_url, "sign": sign}
    finally:
        conn.close()


@app.get("/monitor/share/{sign}", response_class=HTMLResponse)
async def monitor_share_page(sign: str, platform: str = "all"):
    """通过签名访问分享页面（只读）。"""
    conn = get_monitor_db()
    try:
        row = conn.execute(
            "SELECT task_id FROM monitor_share_signs WHERE sign = ?", (sign,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="分享链接无效或已过期")
    finally:
        conn.close()

    # 返回一个只读的分享页面（复用 monitor 模板，但隐藏操作按钮）
    with open(web_dir / "templates" / "monitor.html", "r", encoding="utf-8") as f:
        html = f.read()
    # 隐藏操作按钮，只读模式
    html = html.replace("showCreateTaskModal()", "void(0)")
    html = html.replace("+ 新建监测任务", "只读模式")
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    import socket
    port = int(os.getenv("PORT", 8001))
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(("127.0.0.1", port))
    sock.close()
    if result == 0:
        print(f"Port {port} already in use, skipping start.")
    else:
        print("Starting GEO Publisher Pro on http://0.0.0.0:" + str(port))
        uvicorn.run(app, host="0.0.0.0", port=port)

