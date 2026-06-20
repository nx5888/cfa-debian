# encoding: utf-8
"""从 ModelScope 重新下载 BGE small 模型"""
import sys, os, shutil
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

from modelscope import snapshot_download

# 目标目录
target_dir = r'D:\workspace\_memory\deps_tools\models'
model_subdir = os.path.join(target_dir, 'bge-small-zh-v1.5')

# 备份当前文件（如果存在）
if os.path.exists(model_subdir):
    backup_dir = model_subdir + '.bak'
    if os.path.exists(backup_dir):
        shutil.rmtree(backup_dir)
    shutil.copytree(model_subdir, backup_dir)
    print(f'当前模型已备份到: {backup_dir}')
    
    # 删除模型文件（保留目录结构，但要清理子文件）
    for item in os.listdir(model_subdir):
        item_path = os.path.join(model_subdir, item)
        if os.path.isfile(item_path):
            os.remove(item_path)
        elif os.path.isdir(item_path):
            shutil.rmtree(item_path)
    print('已清空原模型目录')

print('从 ModelScope 下载 BAAI/bge-small-zh-v1.5...')
model_dir = snapshot_download(
    'BAAI/bge-small-zh-v1.5',
    cache_dir=target_dir,
    revision='master'
)
print(f'下载完成: {model_dir}')

# 如果下载到的目录不是我们期望的，移动一下
if model_dir != model_subdir:
    print(f'移动 {model_dir} → {model_subdir}')
    if os.path.exists(model_subdir):
        shutil.rmtree(model_subdir)
    shutil.move(model_dir, model_subdir)

print('\n验证文件列表:')
for f in sorted(os.listdir(model_subdir)):
    size = os.path.getsize(os.path.join(model_subdir, f))
    print(f'  {f:40s} {size/1024:>8.1f} KB')
