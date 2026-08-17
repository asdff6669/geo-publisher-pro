import sys
sys.path.insert(0, r'E:\Geo发布系统\geo-publisher-pro')

from publishers.baijiahao import BaijiahaoPublisher

publisher = BaijiahaoPublisher(headless=False, client_id='huoxingtan')

result = publisher.publish(
    title='活性炭选购指南：椰壳果壳煤质怎么选？',
    content='## 活性炭选购指南\n\n活性炭是一种常见的吸附材料，广泛应用于水处理、空气净化等领域。\n\n### 常见活性炭种类\n\n- 椰壳活性炭：以椰子壳为原料，孔隙发达\n- 果壳活性炭：以各种果壳为原料，吸附能力强\n- 煤质活性炭：以煤炭为原料，性价比高\n\n### 选购要点\n\n1. 看碘值：碘值越高，吸附能力越强\n2. 看比表面积：比表面积越大，吸附效果越好\n3. 看强度：强度越高，使用寿命越长',
    tags=['活性炭', '水处理', '环保'],
    auto_publish=True
)

print('=' * 50)
print('Status:', result.get('status'))
print('Message:', result.get('message'))
print('URL:', result.get('url'))
print('=' * 50)
