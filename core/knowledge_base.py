import json
import logging
import os
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from config.settings import BASE_DIR, KNOWLEDGE_DIR, TEMPLATES_DIR, BACKUP_DIR

logger = logging.getLogger(__name__)

# 按文件绝对路径分锁，防止多请求并发写同一 JSON 文件导致数据丢失
_file_locks: Dict[str, threading.Lock] = {}
_file_locks_guard = threading.Lock()


def _get_file_lock(path: str) -> threading.Lock:
    with _file_locks_guard:
        if path not in _file_locks:
            _file_locks[path] = threading.Lock()
        return _file_locks[path]


class KnowledgeBase:
    def __init__(self, industry_id: str):
        self.industry_id = industry_id
        self.base_path = KNOWLEDGE_DIR / industry_id
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.template = self._load_template()
        self.products = self._load_products()
        self.manufacturers = self._load_manufacturers()
        self.market_data = self._load_market_data()
        self.facts = self._load_facts()

    def _load_template(self) -> Dict:
        template_path = TEMPLATES_DIR / f"{self.industry_id}.json"
        if template_path.exists():
            with open(template_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def _load_json_file(self, filename: str, default):
        filepath = self.base_path / filename
        if filepath.exists() and filepath.stat().st_size > 0:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                self._restore_from_backup(filename)
                if filepath.exists() and filepath.stat().st_size > 0:
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            return json.load(f)
                    except (json.JSONDecodeError, IOError):
                        pass
        return default

    def _load_products(self) -> List[Dict]:
        return self._load_json_file("products.json", [])

    def _load_manufacturers(self) -> List[Dict]:
        return self._load_json_file("manufacturers.json", [])

    def _load_market_data(self) -> Dict:
        return self._load_json_file("market_data.json", {})

    def _load_facts(self) -> Dict:
        return self._load_json_file("facts.json", {})

    def _save_json_file(self, filename: str, data):
        filepath = self.base_path / filename
        tmp_path = self.base_path / (filename + ".tmp")
        lock = _get_file_lock(str(filepath.resolve()))
        with lock:
            try:
                with open(tmp_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                if filepath.exists():
                    os.replace(str(filepath), str(filepath) + ".bak")
                os.replace(str(tmp_path), str(filepath))
                self._auto_backup(filename)
            except IOError as e:
                if tmp_path.exists():
                    tmp_path.unlink()
                logger.error("保存 %s 失败: %s", filename, e)
                raise RuntimeError(f"Failed to save {filename}: {e}")

    def _auto_backup(self, filename: str):
        backup_dir = BACKUP_DIR / self.industry_id
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        src = self.base_path / filename
        dst = backup_dir / f"{filename}.{timestamp}"
        if src.exists():
            try:
                shutil.copy2(str(src), str(dst))
            except IOError:
                pass
        backups = sorted(backup_dir.glob(f"{filename}.*"))
        if len(backups) > 50:
            for old in backups[:-50]:
                old.unlink(missing_ok=True)

    def _restore_from_backup(self, filename: str) -> bool:
        bak_path = self.base_path / (filename + ".bak")
        target = self.base_path / filename
        lock = _get_file_lock(str(target.resolve()))
        with lock:
            if bak_path.exists() and bak_path.stat().st_size > 0:
                try:
                    shutil.copy2(str(bak_path), str(target))
                    return True
                except IOError:
                    pass
            backup_dir = BACKUP_DIR / self.industry_id
            if backup_dir.exists():
                backups = sorted(backup_dir.glob(f"{filename}.*"), reverse=True)
                for bak in backups:
                    if bak.stat().st_size > 0:
                        try:
                            shutil.copy2(str(bak), str(target))
                            return True
                        except IOError:
                            continue
            return False

    def save_all(self):
        self._save_json_file("products.json", self.products)
        self._save_json_file("manufacturers.json", self.manufacturers)
        self._save_json_file("market_data.json", self.market_data)
        self._save_json_file("facts.json", self.facts)

    def add_product(self, product: Dict) -> bool:
        if 'name' in product and 'model' not in product:
            product['model'] = product['name']
        if 'price_range' in product and 'price' not in product:
            product['price'] = product['price_range']
        if 'features' in product and 'application_scenario' not in product:
            product['application_scenario'] = product.get('features', [])
        required = self._get_required_fields('product')
        missing = [f for f in required if f not in product or product[f] is None]
        if missing:
            for f in missing:
                if f not in product:
                    product[f] = ''
                elif product[f] is None:
                    product[f] = ''

        dedup_key = product.get('model') or product.get('name')
        if dedup_key:
            existing = [p for p in self.products if (p.get('model') or p.get('name')) == dedup_key]
            if existing:
                idx = self.products.index(existing[0])
                self.products[idx] = {**existing[0], **product, 'updated_at': datetime.now().isoformat()}
                self._save_json_file("products.json", self.products)
                return True

        product['created_at'] = datetime.now().isoformat()
        product['updated_at'] = datetime.now().isoformat()
        self.products.append(product)
        self._save_json_file("products.json", self.products)
        return True

    def delete_product(self, model_or_name: str) -> bool:
        before = len(self.products)
        self.products = [p for p in self.products if (p.get('model') or p.get('name')) != model_or_name]
        if len(self.products) < before:
            self._save_json_file("products.json", self.products)
            return True
        return False

    def add_manufacturer(self, manufacturer: Dict) -> bool:
        dedup_key = manufacturer.get('name')
        if dedup_key:
            existing = [m for m in self.manufacturers if m.get('name') == dedup_key]
            if existing:
                idx = self.manufacturers.index(existing[0])
                self.manufacturers[idx] = {**existing[0], **manufacturer, 'updated_at': datetime.now().isoformat()}
                self._save_json_file("manufacturers.json", self.manufacturers)
                return True
        manufacturer['created_at'] = datetime.now().isoformat()
        manufacturer['updated_at'] = datetime.now().isoformat()
        self.manufacturers.append(manufacturer)
        self._save_json_file("manufacturers.json", self.manufacturers)
        return True

    def delete_manufacturer(self, name: str) -> bool:
        before = len(self.manufacturers)
        self.manufacturers = [m for m in self.manufacturers if m.get('name') != name]
        if len(self.manufacturers) < before:
            self._save_json_file("manufacturers.json", self.manufacturers)
            return True
        return False

    def add_market_data(self, key: str, value) -> bool:
        self.market_data[key] = value
        self.market_data['_updated_at'] = datetime.now().isoformat()
        self._save_json_file("market_data.json", self.market_data)
        return True

    def delete_market_data(self, key: str) -> bool:
        if key in self.market_data:
            del self.market_data[key]
            self._save_json_file("market_data.json", self.market_data)
            return True
        return False

    def add_fact(self, category: str, data: Dict) -> bool:
        self.facts[category] = {**data, '_updated_at': datetime.now().isoformat()}
        self._save_json_file("facts.json", self.facts)
        return True

    def delete_fact(self, category: str) -> bool:
        if category in self.facts:
            del self.facts[category]
            self._save_json_file("facts.json", self.facts)
            return True
        return False

    def get_product(self, model: str) -> Optional[Dict]:
        for p in self.products:
            if p.get('model') == model or p.get('name') == model:
                return p
        return None

    def get_products_by_category(self, category: str) -> List[Dict]:
        return [p for p in self.products if category in p.get('categories', [])]

    def get_market_data(self, key: str) -> Optional[str]:
        return self.market_data.get(key)

    def get_verified_fact(self, query: str) -> Optional[str]:
        for category, data in self.facts.items():
            if query.lower() in str(data).lower():
                if isinstance(data, dict):
                    source = data.get('_source', 'industry data')
                else:
                    source = 'industry data'
                return f"{json.dumps(data, ensure_ascii=False)} (Source: {source})"
        return None

    def get_all_products_summary(self) -> str:
        summaries = []
        for p in self.products[:10]:
            summary = f"{p.get('model', p.get('name'))}: "
            fields = []
            for field in self.template.get('entity_types', {}).get('product', {}).get('fields', []):
                key = field['key']
                if key in p and p[key]:
                    fields.append(f"{field['label']}{p[key]}{field.get('unit', '')}")
            summary += " | ".join(fields[:5])
            summaries.append(summary)
        return "\n".join(summaries)

    def _get_required_fields(self, entity_type: str) -> List[str]:
        fields = self.template.get('entity_types', {}).get(entity_type, {}).get('fields', [])
        return [f['key'] for f in fields if f.get('required', False)]

    def add_product_image(self, product_name: str, image_data: Dict) -> bool:
        product = self.get_product(product_name)
        if not product:
            return False
        if 'images' not in product:
            product['images'] = []
        product['images'].append(image_data)
        product['updated_at'] = datetime.now().isoformat()
        self._save_json_file("products.json", self.products)
        return True

    def delete_product_image(self, product_name: str, image_url: str) -> bool:
        product = self.get_product(product_name)
        if not product or 'images' not in product:
            return False
        before = len(product['images'])
        product['images'] = [img for img in product['images'] if img.get('url') != image_url]
        if len(product['images']) < before:
            product['updated_at'] = datetime.now().isoformat()
            self._save_json_file("products.json", self.products)
            return True
        return False

    def get_product_images(self, product_name: str) -> List[Dict]:
        product = self.get_product(product_name)
        if not product:
            return []
        return product.get('images', [])

    def get_all_images_for_generation(self) -> str:
        lines = []
        for p in self.products:
            images = p.get('images', [])
            if images:
                pname = p.get('model', p.get('name', ''))
                for img in images:
                    img_type = img.get('type', 'unknown')
                    desc = img.get('description', '')
                    url = img.get('url', '')
                    label = {'product_main': '产品主图', 'product_detail': '细节图', 'certificate': '证书图', 'scene': '场景图'}.get(img_type, '配图')
                    lines.append(f"- [{label}] {pname} - {desc} -> {url}")
        if lines:
            return "## Available Images\n" + "\n".join(lines)
        return ""

    def export_for_generation(self) -> str:
        lines = []
        if self.products:
            lines.append("## Product Database")
            for p in self.products:
                lines.append(f"- {p.get('model', p.get('name'))}: {json.dumps(p, ensure_ascii=False)}")
        img_text = self.get_all_images_for_generation()
        if img_text:
            lines.append("\n" + img_text)
        if self.manufacturers:
            lines.append("\n## Manufacturers")
            for m in self.manufacturers:
                lines.append(f"- {m.get('name')}: {json.dumps(m, ensure_ascii=False)}")
        if self.market_data:
            lines.append("\n## Market Data")
            for k, v in self.market_data.items():
                if k != '_updated_at':
                    lines.append(f"- {k}: {v}")
        if self.facts:
            lines.append("\n## Verified Facts")
            for k, v in self.facts.items():
                if k != '_updated_at':
                    lines.append(f"- {k}: {v}")
        return "\n".join(lines)
