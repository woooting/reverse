# -*- coding: utf-8 -*-
"""Java 后端岗位试采(30~35 分钟):6 关键词 × 10 页列表 + 剩余时间采详情
用法: python java_crawl30.py
(中文关键词写在源码里,避免 PowerShell 传参编码问题)
"""
import sys

sys.argv = [sys.argv[0],
            "--queries", "java,Java后端,后端开发,后端工程师,Java开发,Java架构师",
            "--max-pages", "10",
            "--max-minutes", "30"]

from crawler_iv8 import main

main()
