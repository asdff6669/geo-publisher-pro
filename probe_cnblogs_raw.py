# -*- coding: utf-8 -*-
"""直接调博客园 XML-RPC,绕过 publisher,看原始返回诊断 token 状态"""
import sys
import xmlrpc.client
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from publishers.cnblogs import _make_server_proxy, TIMEOUT_SECONDS
from publishers.cnblogs import CnblogsPublisher

pub = CnblogsPublisher(client_id="youguanche")
blogname = pub.blogname
token = pub.token
print(f"blogname={blogname} token_len={len(token or '')} token前6={token[:6] if token else ''}")

server = _make_server_proxy(blogname)

# 1. getUsersBlogs: 最轻量,仅验证 token+blogname 是否被服务端接受
print("\n[1] metaWeblog.getUsersBlogs (验证凭据有效性)...")
try:
    blogs = server.blogger.getUsersBlogs("appkey", blogname, token)
    print("  ✅ 成功! 返回博客数:", len(blogs))
    for b in blogs[:3]:
        print("   -", b.get("blogName"), "|", b.get("url"), "| blogid=", b.get("blogid"))
except xmlrpc.client.Fault as e:
    print(f"  ❌ Fault {e.faultCode}: {e.faultString}")
except Exception as e:
    print(f"  ❌ {type(e).__name__}: {e}")

# 2. getRecentPosts: 取最近一篇(之前的活性炭那篇),验证读权限
print("\n[2] metaWeblog.getRecentPosts (读最近文章)...")
try:
    recent = server.metaWeblog.getRecentPosts(blogname, blogname, token, 3)
    print("  ✅ 成功! 最近文章数:", len(recent))
    for p in recent[:3]:
        print("   -", p.get("title"), "| postid=", p.get("postid"), "| ", str(p.get("link"))[:60])
except xmlrpc.client.Fault as e:
    print(f"  ❌ Fault {e.faultCode}: {e.faultString}")
except Exception as e:
    print(f"  ❌ {type(e).__name__}: {e}")

# 3. newPost 草稿: 最小内容,看能否写入
print("\n[3] metaWeblog.newPost 草稿 (最小写入测试)...")
try:
    post = {"title": "[probe] connectivity test", "description": "probe body"}
    pid = server.metaWeblog.newPost(blogname, blogname, token, post, False)
    print(f"  ✅ 草稿创建成功! postid={pid}")
except xmlrpc.client.Fault as e:
    print(f"  ❌ Fault {e.faultCode}: {e.faultString}")
except Exception as e:
    print(f"  ❌ {type(e).__name__}: {e}")
