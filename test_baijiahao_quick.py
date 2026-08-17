import sys
sys.path.insert(0, r'E:\Geo发布系统\geo-publisher-pro')

from publishers.baijiahao import BaijiahaoPublisher

publisher = BaijiahaoPublisher(headless=True, client_id='huoxingtan')

result = publisher.publish(
    title='活性炭选购指南：椰壳果壳煤质怎么选？',
    content='## 活性炭选购指南\n\n活性炭是一种常见的吸附材料。\n\n### 选购要点\n\n1. 看碘值\n2. 看比表面积\n3. 看强度',
    tags=['活性炭'],
    auto_publish=True
)

print('RESULT_STATUS:', result.get('status'))
print('RESULT_MESSAGE:', result.get('message'))
print('RESULT_URL:', result.get('url'))
