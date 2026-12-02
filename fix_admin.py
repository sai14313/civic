content = open('d:/civicissues/civicconnect/backend/routers/admin.py', 'r').read()
lines = content.split('\n')
# Remove lines 211-244 (1-indexed) -> indices 211-243
# Keep: lines[:211] + lines[244:]
new_lines = lines[:211] + lines[244:]
with open('d:/civicissues/civicconnect/backend/routers/admin.py', 'w') as f:
    f.write('\n'.join(new_lines))
print('Done - removed leftover code')