# 第三轮脱敏与 secret 检查

## 范围与结果

- 功能基线为 `291575c`。检查范围包括相对此基线的全部新增行、最终暂存的第三轮证据正文，以及完整 Git 历史；没有只扫描示例而遗漏实现或测试。
- 默认 gitleaks 规则未禁用；没有设置 `GITLEAKS_CONFIG`，没有新增 `.gitleaks.toml`，原有 `.gitleaksignore` 与基线一致。
- 新增行专项扫描和第三轮证据目录扫描均为退出码 **0**，JSON 报告均为 `[]`。暂存后再次复扫，覆盖安全说明和核验报告自身，结果相同。
- 历史扫描退出码 **1**，22 个提交中保留 **1 条已核实误报**：提交 `8d50cf76e0ebf9b2d4910fa5743350c9d1025aaf` 的 `web-h5/src/main.ts:64` 是 localStorage 固定命名空间，不是访问凭据，且不在本次功能差异中。不将此结果宣称为全历史零命中。
- 历史报告证据副本的 `Author`、`Email` 已替换为 `REDACTED`；第二轮报告中的同类个人元数据同步脱敏。原始临时报告不提交。

## 实际扫描命令

历史扫描命令（原始输出仅写入临时目录，脱敏副本在本目录）：

```bash
/usr/bin/gitleaks detect --source . --no-banner --redact \
  --report-format json \
  --report-path "$TMPDIR/round3-gitleaks-history.json" \
  > "$TMPDIR/round3-gitleaks-history.txt" 2>&1
```

实际结果：退出码 1，1 条上述历史误报；不是新增泄密。

最终暂存后的复扫命令如下。此时 `git ls-files --others --exclude-standard` 为空，因此相对基线的工作树差异包含所有待提交内容；没有遗漏未跟踪文件。

```bash
set -euo pipefail
check_dir="$(mktemp -d /data/factory-tmp/auto-20261223-campus-application-guide/round3/final-security.XXXXXX)"
test -z "$(git ls-files --others --exclude-standard)"
test -z "${GITLEAKS_CONFIG:-}"
test ! -e .gitleaks.toml
git diff --exit-code 291575c -- .gitleaksignore
git diff --unified=0 291575c -- | awk '/^\+\+\+/ {next} /^\+/ {print substr($0,2)}' > "$check_dir/added-lines.txt"
/usr/bin/gitleaks detect --pipe --no-banner --redact \
  --report-format json --report-path "$check_dir/added-lines.json" \
  < "$check_dir/added-lines.txt" > "$check_dir/added-lines.log" 2>&1
/usr/bin/gitleaks detect --no-git --source review-evidence/application-guide-round3 \
  --no-banner --redact --report-format json \
  --report-path "$check_dir/evidence.json" > "$check_dir/evidence.log" 2>&1
```

实际结果：两条扫描命令均退出 0；两个 JSON 报告均为 `[]`。扫描日志写在仓库外，避免把扫描输出再次变成待扫描的输入。此前有完整命令、输入哈希和退出码的扫描记录见 `secret-check-results.json`，最终复扫未修改该历史记录。

## 个人信息、URL 与源码误报

- 第三轮全部证据正文核验邮箱、中国大陆手机号和身份证号格式；没有真实个人信息模式命中。业务示例均为合成数据，外部办理地址使用保留域 `.invalid`。
- URL 用户名、口令及敏感查询参数核验无命中。日志中的 `127.0.0.1` 为本地服务，`docs.pytest.org`、`mirrors.aliyun.com` 为公开文档或软件包服务，不属于校园业务凭据。
- 邮箱表达式曾将真实 diff 的 Python 装饰器误判为邮箱。只对 README、完整 diff 和补丁中精确的源码装饰器前缀分类为误报；没有改写源码或删除真实 diff。逐条文件与行号保留在 `review-verification.json`。
- `web-03` 的原始 `npm ci` 另报告既有依赖有 6 个漏洞（1 low、1 moderate、2 high、2 critical）。依赖文件没有改动；secret 检查通过不代表依赖无漏洞，也没有执行范围外的自动升级。

## 最终一致性检查

```bash
git diff --cached --check
git apply --check --reverse review-evidence/application-guide-round3/feature-diff.patch
/usr/local/bin/python /tmp/campus-guide-round3-verify.py --check-only
```

首次暂存空白检查定位到展示用 transcript 的三处失败代码框空行尾空格，现已仅去除这些尾空格；逐字原始输出与哈希仍完整保留在 `workflow-results.json`。再次执行三项均通过：暂存差异无空白错误、功能补丁可反向校验；35 条工作流原命令的最终结果均成功，36 次尝试完整保留，58 个旧测试与 5 份配置不变，4 次 CLI 执行成功，输出哈希及脱敏核验一致。首次前端超时、既有条件跳过和依赖漏洞均在 README 如实列出。
