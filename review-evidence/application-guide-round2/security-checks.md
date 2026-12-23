# 脱敏与安全检查

## 检查命令

以下检查针对当前工作区和本次相对父提交的变更执行：

```bash
/usr/bin/gitleaks detect --source . --no-banner --redact \
  --report-format json \
  --report-path /tmp/campus-application-guide-gitleaks.json

git diff --check 291575c HEAD
git apply --unidiff-zero --check --reverse \
  review-evidence/application-guide-round2/parent-diff.patch

git diff --unified=0 291575c HEAD -- . ':!review-evidence/application-guide-round2' \
  | rg '^\\+[^+].*https?://'
```

## 结果

- 指定的完整仓库命令退出码为 `1`，报告见 `gitleaks-report.json`；唯一命中是父提交历史中的 `web-h5/src/main.ts:64` `plannerStorageKey` 泛化 API key 误报，该文件不在本次差异中。
- 对本次 `291575c..HEAD` 新增行执行的专项扫描退出码为 `0`，报告为 `[]`，副本见 `gitleaks-diff-report.json`，因此本次新增内容未发现 secret。
- `git diff --check` 退出码为 `0`，未发现空格或冲突标记错误。
- 完整父提交补丁反向应用检查退出码为 `0`，说明 `parent-diff.patch` 可逆且未被截断。
- 新增行中的外部链接仅为 `example.invalid` 示例域名；说明文档中的 `localhost` 和 `127.0.0.1` 仅用于本地 API 命令，没有新增真实校园域名、令牌或凭据。
- CLI 示例输入 `examples/application_guide/notices.json` 前后 SHA-256 均为 `90a863ebf63087809c0b51cc339336ca5be066b007cc2f05a7808c517a4eca1e`。

扫描文件清单、URL 检查原始输出和变更文件列表见 `security-scan-files.txt`。
