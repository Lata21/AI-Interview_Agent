content = open('app/storage/candidate_store.py', encoding='utf-8').read()
old = '                    "summary": f"\u91cd\u590d {len(repeated_topics)} / \u65b0\u589e {len(new_topics)} / \u6539\u6b63 {len(fixed_topics)}",'
new = '                    "summary": f"Repeated {len(repeated_topics)} / New {len(new_topics)} / Fixed {len(fixed_topics)}",'
if old in content:
    content = content.replace(old, new)
    print('Replaced summary string')
else:
    print('NOT FOUND')
    import re
    matches = re.findall(r'[\u4e00-\u9fff]+', content)
    print('Remaining Chinese:', set(matches))
open('app/storage/candidate_store.py', 'w', encoding='utf-8').write(content)
print('Done')
