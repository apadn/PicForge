"""允许通过 python -m picforge 启动；也是 PyInstaller 的入口。"""

import sys

from picforge.main import main

if __name__ == "__main__":
    sys.exit(main())
