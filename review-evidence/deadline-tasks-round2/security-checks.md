# 脱敏与密钥检查

扫描范围为相对功能前基线 `5e93531` 和第一轮 `572a27d` 的变更文件并集，加全部未跟踪文件；最终扫描包含本证据目录。文件清单见 `security-scan-files.txt`。不扫描忽略的虚拟环境、依赖、浏览器或构建产物。

## 脱敏核验与扫描快照

在仓库根执行以下命令；只复制本次提交范围，不带仓库旧 `.gitleaksignore` 或自定义规则。正则用于筛查明显个人信息，通知字段、来源及示例链接另行逐项核对；不把自动模式扫描宣称为对任意敏感信息的绝对保证。

```bash
export SCAN_ROOT=$(mktemp -d /tmp/campus-deadline-round2-secrets-XXXXXX)
python3 - <<'PY'
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

root = Path.cwd()
snapshot = Path(os.environ['SCAN_ROOT'])
paths = set()
for revision in ('5e93531', '572a27d'):
    paths.update(subprocess.check_output(['git', 'diff', '--name-only', revision, '--'], text=True).splitlines())
paths.update(subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard'], text=True).splitlines())
paths = sorted(path for path in paths if (root / path).is_file())
patterns = {
    '邮箱': r'(?<![A-Za-z0-9._%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    '手机号': r'(?<![A-Za-z0-9])1[3-9]\d{9}(?![A-Za-z0-9])',
    '身份证号': r'(?<![A-Za-z0-9])\d{17}[0-9Xx](?![A-Za-z0-9])',
    '私钥': r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
}
for relative in paths:
    content = (root / relative).read_text()
    for label, pattern in patterns.items():
        assert not re.search(pattern, content), (relative, label)
    target = snapshot / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / relative, target)
fixture = root / 'examples/deadline_tasks/notices.json'
notices = json.loads(fixture.read_text())['notices']
fields = {'id', 'title', 'content', 'published_at', 'source', 'url'}
offices = {'学生事务办公室', '教务服务办公室', '住宿服务办公室'}
for notice in notices:
    assert set(notice) <= fields
    assert notice['id'].startswith('deadline-')
    assert notice['source'] in offices
    if notice.get('url'):
        assert urlparse(notice['url']).hostname == 'example.invalid'
print(f'提交范围 {len(paths)} 个文本文件：邮箱、手机号、身份证号和私钥模式匹配均为 0。')
print(f'{len(notices)} 条通知均仅含通知字段，无姓名、学号、账号字段；来源均为虚构办公室，链接域名仅 example.invalid。')
print('示例 SHA-256：' + hashlib.sha256(fixture.read_bytes()).hexdigest())
manifest = root / 'review-evidence/deadline-tasks-round2/security-scan-files.txt'
manifest.write_text('\n'.join(paths) + '\n')
PY
```

退出码：`0`。stdout：

```text
提交范围 27 个文本文件：邮箱、手机号、身份证号和私钥模式匹配均为 0。
5 条通知均仅含通知字段，无姓名、学号、账号字段；来源均为虚构办公室，链接域名仅 example.invalid。
示例 SHA-256：e64dabb1e6e01e860006eb9e99f01b9b66a83a8376ca92e9dc1640c295e75f0f
```

stderr 为空。示例正文不包含真实姓名、学号或账号；通知 ID 为 `deadline-*`，不是学生身份。代码、既有冒烟及工作流完整输出另由密钥扫描覆盖。

## Gitleaks 默认规则扫描

以下命令在上述快照目录内执行；`REPORT` 是本仓库 `review-evidence/deadline-tasks-round2/gitleaks-report.json` 的绝对路径。没有基线排除、忽略文件、自定义规则或降低失败退出码。

```bash
REPORT="$PWD/review-evidence/deadline-tasks-round2/gitleaks-report.json"
(
  cd "$SCAN_ROOT"
  env -u GITLEAKS_CONFIG gitleaks detect --no-git --source . --no-banner --redact --report-format json --report-path "$REPORT"
)
```

退出码：`0`。完整 stdout/stderr：

```text
\x1b[90m2:09AM\x1b[0m \x1b[32mINF\x1b[0m scan completed in 249ms
\x1b[90m2:09AM\x1b[0m \x1b[32mINF\x1b[0m no leaks found
```

报告：`gitleaks-report.json` 为 `[]`（0 项泄露）。本记录、报告和文件清单生成后再次按相同流程复扫，确保最终新增证据也在扫描范围内。
