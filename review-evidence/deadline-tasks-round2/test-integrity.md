# 既有测试完整性核对

以下命令在本轮最终源码工作区实际执行；所有退出码必须为 0。

## 六个既有浏览器相关文件与功能前基线一致

```bash
git diff --exit-code 5e93531 -- scripts/smoke-coursework-deadlines.py scripts/smoke-exam-itinerary.py scripts/smoke-study-sessions.py scripts/smoke_assignment_calendar_preview.sh web-h5/package.json web-h5/playwright.study-sessions.config.ts
```

退出码：`0`。

stdout：

```text
（空，无差异）
```

stderr：

```text
（空）
```

## 既有测试未修改、删除或减少断言

```bash
git diff --exit-code 5e93531 -- '*test*' ':!smart_campus_assistant/notice_digest/test_deadlines.py' ':!pytest.ini' ':!review-evidence/deadline-tasks-round2'
```

退出码：`0`。

stdout：

```text
（空，无差异）
```

stderr：

```text
（空）
```

## 既有冒烟脚本与依赖未修改

```bash
git diff --exit-code 5e93531 -- 'scripts/*smoke*' ':!scripts/smoke_campus_deadline_tasks.py'
```

退出码：`0`。

stdout：

```text
（空，无差异）
```

stderr：

```text
（空）
```

## 工作流只增加两条检查，pytest 不过滤或跳过测试

```bash
/usr/bin/python3 - <<'PY'
import subprocess
from pathlib import Path
import yaml

baseline = yaml.safe_load(subprocess.check_output(['git', 'show', '5e93531:.github/workflows/ci.yml'], text=True))
current = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())
additions = {
    'python -m pytest -q smart_campus_assistant/notice_digest/test_deadlines.py',
    'python scripts/smoke_campus_deadline_tasks.py',
}
steps = current['jobs']['backend']['steps']
assert sum(step.get('run') in additions for step in steps) == 2
current['jobs']['backend']['steps'] = [step for step in steps if step.get('run') not in additions]
assert current == baseline
assert Path('pytest.ini').read_text() == '[pytest]\npythonpath = .\n'
print('全部既有 workflow 步骤、job、环境、顺序完全保留；pytest.ini 仅设置 pythonpath。')
PY
```

退出码：`0`。

stdout：

```text
全部既有 workflow 步骤、job、环境、顺序完全保留；pytest.ini 仅设置 pythonpath。
```

stderr：

```text
（空）
```

## 逐字节检查全部基线测试及冒烟文件

```bash
python - <<'PY'
import subprocess
from pathlib import Path

paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', '5e93531'], text=True).splitlines()
tests = [path for path in paths if not path.startswith('review-evidence/') and ('test' in Path(path).name or 'e2e' in Path(path).parts)]
smokes = [path for path in paths if path.startswith('scripts/') and 'smoke' in Path(path).name]
for path in sorted(set(tests + smokes)):
    original = subprocess.check_output(['git', 'show', f'5e93531:{path}'])
    assert Path(path).read_bytes() == original, path
print(f'基线测试文件 {len(tests)} 个、冒烟脚本及依赖文件 {len(smokes)} 个，全部逐字节一致。')
PY
```

退出码：`0`。

stdout：

```text
基线测试文件 58 个、冒烟脚本及依赖文件 25 个，全部逐字节一致。
```

stderr：

```text
（空）
```

## 六个恢复文件的 SHA-256

以下哈希对基线内容与本轮实际文件逐项核对一致。

| 文件 | SHA-256 |
| --- | --- |

| `scripts/smoke-coursework-deadlines.py` | `30b42697f7fbcee877472d494a09026327168c4849ef94fa13303062e5475f19` |

| `scripts/smoke-exam-itinerary.py` | `64cc673925c99a9ec289e6e72603837fe28d1144ccd9cbef9c6db7c30c18c031` |

| `scripts/smoke-study-sessions.py` | `237c91fe0485a041aa36c54147f97b8f1eaf2e64cbac6779141a97abf40e1abc` |

| `scripts/smoke_assignment_calendar_preview.sh` | `5f68a2574bde1fe2099773bc2c305a2a7657c4a764cae1ad5fd2b1fb5b5c314b` |

| `web-h5/package.json` | `ec667df2412430dde8a26393b3514f8d7db66623bf629daad415de23bc8258bf` |

| `web-h5/playwright.study-sessions.config.ts` | `21dc4d657c637fe5a18d6151fdd3dc721d98dca70026ac7a07b5dd94555f1ac5` |
