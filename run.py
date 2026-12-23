"""命令行启动入口（带控制台，方便开发调试）."""

import sys
from snaptrans.app import main

if __name__ == "__main__":
    sys.exit(main())
