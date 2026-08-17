# -*- coding: utf-8 -*-
"""诊断2: 试 svccs 作 blogname + 抓 500 的原始响应体"""
import sys
import socket
import http.client
import ssl
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from publishers.cnblogs import CnblogsPublisher
pub = CnblogsPublisher(client_id="youguanche")
token = pub.token

# 候选 blogname: 园号 vs 博客名
candidates = ["3831858", "svccs"]

for bn in candidates:
    print(f"\n=== blogname='{bn}' ===")
    endpoint = f"/metaweblog/{bn}/rpc.aspx"  # 博客园备用路径
    # 标准端点
    for label, path in [("标准", f"/metaweblog/{bn}"), ("rpc.aspx", f"/metaweblog/{bn}/rpc.aspx")]:
        body_xml = f"""<?xml version='1.0'?>
<methodCall><methodName>blogger.getUsersBlogs</methodName>
<params>
<param><value><string>appkey</string></value></param>
<param><value><string>{bn}</string></value></param>
<param><value><string>{token}</string></value></param>
</params></methodCall>"""
        try:
            ctx = ssl.create_default_context()
            conn = http.client.HTTPSConnection("rpc.cnblogs.com", timeout=20, context=ctx)
            conn.request("POST", path, body_xml.encode("utf-8"), {
                "Content-Type": "text/xml; charset=utf-8",
                "User-Agent": "geo-publisher-pro/probe",
            })
            resp = conn.getresponse()
            data = resp.read().decode("utf-8", errors="replace")
            print(f"  [{label}] HTTP {resp.status} {resp.reason}")
            print(f"  Headers: Content-Type={resp.getheader('Content-Type')}")
            print(f"  Body(前500字): {data[:500]}")
            conn.close()
        except Exception as e:
            print(f"  [{label}] {type(e).__name__}: {e}")
