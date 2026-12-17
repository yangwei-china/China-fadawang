#!/bin/bash
# 双击启动：抓取「法答网精选答问」（增量更新）
# 用法：在访达中双击本文件即可运行；也可在终端执行 ./双击启动.command

# 定位本文件所在目录（即工作目录）
DIR="$(cd "$(dirname "$0")" && pwd)"

# 优先使用 PATH 中的 python3，找不到则回退系统 python3
PYTHON="$(command -v python3 2>/dev/null || echo /usr/bin/python3)"

echo "启动脚本：$DIR/脚本/fadawang_spider.py"
echo "----------------------------------------"

"$PYTHON" "$DIR/脚本/fadawang_spider.py"
CODE=$?

echo "----------------------------------------"
if [ $CODE -eq 0 ]; then
    echo "运行完成（退出码 0）。"
else
    echo "运行出错（退出码 $CODE），请查看上方提示。"
fi
echo ""
read -r -p "按回车键关闭本窗口..." _
