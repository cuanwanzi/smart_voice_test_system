smart_voice_test_system/
│
├── config/
│   ├── __init__.py
│   ├── settings.py           # 全局配置
│   ├── logging_config.py      # 日志配置
│   └── model_config.yaml      # 模型配置
│
├── core/
│   ├── __init__.py
│   ├── test_controller.py     # 测试主控制器
│   ├── test_manager.py        # 测试管理器
│   └── result_analyzer.py     # 结果分析器
│
├── modules/
│   ├── __init__.py
│   │
│   ├── test_generation/
│   │   ├── __init__.py
│   │   ├── generator.py           # 测试用例生成器
│   │   ├── prompt_engineer.py     # 提示词工程器
│   │   ├── model_manager.py       # 大模型管理器
│   │   ├── local_model_loader.py  # 本地模型加载器
│   │   ├── case_parser.py         # 用例解析器
│   │   ├── case_validator.py      # 用例验证器
│   │   └── templates/
│   │       ├── base_templates.yaml
│   │       └── domain_templates.yaml
│   │
│   ├── speech/
│   │   ├── __init__.py
│   │   ├── speech_controller.py    # 语音控制器
│   │   ├── asr/
│   │   │   ├── __init__.py
│   │   │   ├── base_asr.py          # ASR基类
│   │   │   ├── aliyun_asr.py        # 阿里云ASR实现
│   │   │   ├── local_asr.py         # 本地ASR实现
│   │   │   └── audio_processor.py   # 音频预处理
│   │   ├── tts/
│   │   │   ├── __init__.py
│   │   │   ├── base_tts.py          # TTS基类
│   │   │   ├── aliyun_tts.py        # 阿里云TTS实现
│   │   │   ├── local_tts.py         # 本地TTS实现
│   │   │   └── text_processor.py    # 文本预处理
│   │   └── quality/
│   │       ├── __init__.py
│   │       ├── speech_quality.py    # 语音质量评估
│   │       └── metrics.py           # 评估指标
│   │
│   ├── vehicle/
│   │   ├── __init__.py
│   │   ├── vehicle_controller.py     # 车辆控制器
│   │   ├── protocols/
│   │   │   ├── __init__.py
│   │   │   ├── adb_protocol.py       # ADB通讯
│   │   │   ├── canoe_protocol.py     # CANoe通讯
│   │   │   ├── uds_protocol.py       # UDS诊断
│   │   │   └── doip_protocol.py      # DoIP通讯
│   │   ├── commands/
│   │   │   ├── __init__.py
│   │   │   ├── command_parser.py     # 命令解析器
│   │   │   ├── command_executor.py   # 命令执行器
│   │   │   └── command_queue.py      # 命令队列
│   │   ├── data/
│   │   │   ├── __init__.py
│   │   │   ├── signal_collector.py   # 信号采集器
│   │   │   ├── status_monitor.py     # 状态监控器
│   │   │   ├── diagnostic.py         # 故障诊断器
│   │   │   └── logger.py             # 日志记录器
│   │   └── security/
│   │       ├── __init__.py
│   │       ├── access_control.py     # 访问控制器
│   │       ├── command_validator.py  # 命令验证器
│   │       ├── exception_handler.py  # 异常处理器
│   │       └── security_policy.py    # 安全策略
│   │
│   └── common/
│       ├── __init__.py
│       ├── utils.py                  # 通用工具
│       ├── exceptions.py             # 自定义异常
│       └── constants.py               # 常量定义
│
├── data/
│   ├── test_cases/                    # 测试用例存储
│   ├── audio_files/                    # 音频文件
│   │   ├── input/                      # 输入音频
│   │   └── output/                     # 输出音频
│   ├── logs/                           # 日志文件
│   ├── reports/                        # 测试报告
│   └── models/                         # 本地模型文件
│
├── tests/
│   ├── __init__.py
│   ├── test_generation/
│   ├── test_speech/
│   ├── test_vehicle/
│   └── integration/
│
├── scripts/
│   ├── start_test.py                   # 启动测试脚本
│   ├── train_model.py                   # 模型训练脚本
│   └── analyze_results.py               # 结果分析脚本
│
├── docs/
│   ├── api_reference.md
│   └── user_guide.md
│
├── requirements.txt
├── setup.py
└── README.md
