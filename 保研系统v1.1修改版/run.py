# -*- coding: utf-8 -*-
"""run.bat 的入口：复用 launcher.py 的一键启动逻辑。

这样「启动系统.bat」和「run.bat」两个名字都能用，
实际启动的是同一套服务（Flask 单端口同时提供接口和页面）。
"""

from launcher import main

if __name__ == "__main__":
    raise SystemExit(main())
