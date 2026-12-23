"""无控制台静默启动入口（双击或开机自启时使用，直接隐藏在系统托盘）."""

import sys
from snaptrans.app import main

if __name__ == "__main__":
    sys.exit(main())
