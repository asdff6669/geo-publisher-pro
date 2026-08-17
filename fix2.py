filepath = r'E:\Geo发布系统\geo-publisher-pro\publishers\csdn.py'
with open(filepath, 'r', encoding='utf-8') as f:
    content = f.read()

# Fix: Remove the Python-style comment inside JS evaluate block
old = '                    modals.forEach(m => m.remove());\n                    # Also remove beginner guide overlay that blocks the publish button\n                    document.querySelectorAll('

new = '                    modals.forEach(m => m.remove());\n                    document.querySelectorAll('

if old in content:
    # Only replace the first occurrence (in the first modal removal block)
    content = content.replace(old, new, 1)
    print('Fixed: Removed Python-style comment from JS block')
else:
    print('Pattern not found, checking...')
    idx = content.find('# Also remove beginner guide')
    if idx > 0:
        print(f'Found at index {idx}')
        print(repr(content[idx-50:idx+100]))

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(content)
print('Saved')
