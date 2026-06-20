# Git工作流最佳实践
> **来源**: Conventional Commits规范、GitFlow与Trunk-Based争论2026、Pre-commit文档、CFA仓库
> **分类**: software_eng
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

一个健壮的Git工作流确保代码历史可读、发布可复现、协作可扩展。关键实践包括用于结构化提交信息的Conventional Commits、分支策略（用于CI/CD的基于主干或用于发布管理的GitFlow）、代码审查清单、用于自动化质量门的pre-commit钩子、通过`git-cliff`等工具管理CHANGELOG以及用于发布的语义化版本控制。

## 内容

### 1. Conventional Commits（约定式提交）

结构化提交信息支持自动生成CHANGELOG和语义化版本控制：

```
<类型>(<范围>): <描述>

[可选正文]
[可选脚注]
```

**类型**：
- `feat`：新功能（次版本号递增）
- `fix`：Bug修复（补丁版本号递增）
- `docs`：文档变更
- `style`：格式调整，无逻辑变更
- `refactor`：代码重构，无行为变更
- `test`：添加/更新测试
- `chore`：构建/配置/维护

**CFA应用**（示例）：
```
feat(honeypot): 为端口2222处理器添加速率限制

实现每IP最大10连接/分钟。
关闭 #42
```

### 2. 分支策略：基于主干 vs GitFlow

| 方面 | 基于主干 | GitFlow |
|--------|-------------|---------|
| 主分支 | `main`（始终可部署） | `main` + `develop` |
| 功能开发 | 短期功能分支（< 1天） | 从`develop`拉出的功能分支 |
| 发布 | 在`main`上打标签 | `release/`分支 |
| 热修复 | 直接到`main` | `hotfix/`分支到`main` + `develop` |
| 最适合 | CI/CD、SaaS、小团队 | 版本化发布、大团队 |

**CFA应用**：CFA采用基于主干的开发方式。`main`始终可部署。功能分支生命周期短，通过squash合并保持历史线性。

### 3. 代码审查清单

合并任何PR之前：

- [ ] 代码是否符合项目风格（ruff/flake8）？
- [ ] 是否有类型注解（mypy/pyright）？
- [ ] 是否有测试覆盖此次变更？
- [ ] 现有测试是否通过？
- [ ] 如果变更行为，是否有文档更新？
- [ ] 是否没有提交密钥/凭据？
- [ ] 提交信息是否符合Conventional Commits格式？
- [ ] 代码是否优雅地处理了错误状态？
- [ ] 是否没有注释掉的代码？

### 4. Pre-commit钩子

使用pre-commit自动化质量门：

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/charliermarsh/ruff-pre-commit
    rev: v0.4.0
    hooks:
      - id: ruff
        args: [--fix]
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.9.0
    hooks:
      - id: mypy
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-json
      - id: check-yaml
```

### 5. CHANGELOG管理

使用`git-cliff`从Conventional Commits自动生成CHANGELOG：

```bash
git-cliff --output CHANGELOG.md
```

**CFA应用**：CHANGELOG在每个发布周期从`feat:`和`fix:`提交生成。

### 6. 语义化版本控制

```
主版本号.次版本号.补丁版本号
```

- **主版本号**：破坏性API/不兼容变更
- **次版本号**：新功能，向后兼容
- **补丁版本号**：Bug修复，向后兼容

预发布：`1.0.0-alpha.1`、`1.0.0-beta.2`

## 对CFA的适用性

CFA的Git历史遵循Conventional Commits以自动生成发布说明。基于主干的分支保持部署管道简单。Pre-commit钩子在任何提交到达远程之前强制执行ruff格式化和mypy类型检查。仓库根目录中的`.pre-commit-config.yaml`将这些规则固化。

## 参考

- Conventional Commits：https://www.conventionalcommits.org/
- 语义化版本控制：https://semver.org/
- git-cliff：https://git-cliff.github.io/
- Pre-commit：https://pre-commit.com/
- CFA源码：`.pre-commit-config.yaml`、`CHANGELOG.md`（如果存在）
