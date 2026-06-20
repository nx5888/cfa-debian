# 教训：filter-branch 后 force push 耗时剧增

## 现象
`git filter-branch --index-filter` 重写历史后，`git push origin main --force`
从之前的即时推送变为耗时约 7 分钟（539MB 仓库）。

## 原因
filter-branch 重写了全部 commit，所有 SHA 都变了。git 无法做增量推送，
必须重新与远端协商整个对象集。远端虽然有相同内容的 blob，但 tree 对象
全部不同（因为移除了 deps_tools/ 和 _cache/ 目录）。

## 对比
| 场景 | 推送方式 | 耗时 |
|------|---------|------|
| 增量 3-5 个新 commit | git push origin main | 即时 |
| filter-branch 重写全部历史 | git push --force | ~7 分钟 |

## 教训
- 做历史重写前要预留足够推送时间（估算：每 100MB 约 1-2 分钟）
- git push --force 不支持断点续传，中间断开需重来
- GitHub 对大文件（>50MB）有警告，不影响推送但会增加耗时
- 不要在短超时（<5 分钟）的 shell 中执行此类推送

## 下次改进
如果需要从远端移除已推送的目录，优先考虑：
1. **BFG Repo-Cleaner** — 比 filter-branch 快 10-100 倍
2. 如果目录只在后面几个 commit 出现，直接用 git rebase -i 删除对应 commit
3. 浅克隆 + 变基 — 只重写必要部分
