"""
为 Python embed 版本安装 pip
运行方式: python install_pip_for_embed.py
"""
import os
import sys
import urllib.request
import subprocess

print("=" * 60)
print("为 Python Embed 版本安装 pip")
print("=" * 60)

# 1. 下载 get-pip.py
print("\n[1/4] 下载 get-pip.py...")
get_pip_url = "https://bootstrap.pypa.io/get-pip.py"
get_pip_path = "get-pip.py"

try:
    urllib.request.urlretrieve(get_pip_url, get_pip_path)
    print("✓ 下载成功")
except Exception as e:
    print(f"✗ 下载失败: {e}")
    print("请手动访问 https://bootstrap.pypa.io/get-pip.py 下载")
    sys.exit(1)

# 2. 修改 python312._pth 文件
print("\n[2/4] 配置 Python 路径...")
python_dir = os.path.dirname(sys.executable)
pth_file = os.path.join(python_dir, "python312._pth")

if os.path.exists(pth_file):
    try:
        with open(pth_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # 取消注释 import site
        new_content = content.replace("#import site", "import site")

        # 添加 Lib\site-packages
        if "Lib\\site-packages" not in new_content:
            new_content = new_content.strip() + "\nLib\\site-packages\n"

        with open(pth_file, 'w', encoding='utf-8') as f:
            f.write(new_content)

        print(f"✓ 已修改 {pth_file}")
    except Exception as e:
        print(f"✗ 修改失败: {e}")
        print("请手动编辑文件，取消 '#import site' 的注释")
else:
    print(f"✗ 未找到 {pth_file}")

# 3. 安装 pip
print("\n[3/4] 安装 pip...")
try:
    subprocess.run([sys.executable, get_pip_path], check=True)
    print("✓ pip 安装成功")
except Exception as e:
    print(f"✗ 安装失败: {e}")
    sys.exit(1)

# 4. 验证
print("\n[4/4] 验证安装...")
try:
    result = subprocess.run([sys.executable, "-m", "pip", "--version"],
                          capture_output=True, text=True, check=True)
    print(f"✓ {result.stdout.strip()}")
except Exception as e:
    print(f"✗ 验证失败: {e}")
    sys.exit(1)

print("\n" + "=" * 60)
print("✓ 安装完成！")
print("现在可以运行：python -m pip install -r requirements.txt")
print("=" * 60)
