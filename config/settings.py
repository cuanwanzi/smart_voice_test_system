
import os
from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent

# 环境配置
ENV = os.getenv('ENV', 'development')  # development, testing, production

# 数据库配置（可选）
DATABASE_CONFIG = {
    'sqlite': {
        'path': BASE_DIR / 'data' / 'database' / 'test.db'
    },
    'postgresql': {
        'host': os.getenv('DB_HOST', 'localhost'),
        'port': int(os.getenv('DB_PORT', 5432)),
        'database': os.getenv('DB_NAME', 'voice_test'),
        'user': os.getenv('DB_USER', 'postgres'),
        'password': os.getenv('DB_PASSWORD', '')
    }
}

# 服务配置
SERVICE_CONFIG = {
    'aliyun': {
        'asr': {
            'url': os.getenv('ALIYUN_ASR_URL', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1'),
            'appkey': os.getenv('ALIYUN_ASR_APPKEY', 'WsUnkzoBhXeeA8ZZ'),
            'token': os.getenv('ALIYUN_ASR_TOKEN', 'f36abaf834b44f9082ab23813e10f714')
        },
        'tts': {
            'url': os.getenv('ALIYUN_TTS_URL', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1'),
            'appkey': os.getenv('ALIYUN_TTS_APPKEY', 'dARdaEToXpSjRMLW'),
            'token': os.getenv('ALIYUN_TTS_TOKEN', 'f36abaf834b44f9082ab23813e10f714'),
            'default_voice': os.getenv('ALIYUN_TTS_VOICE', 'xiaoyun')
        }
    },
    'deepseek': {
        'api_key': os.getenv('DEEPSEEK_API_KEY', ''),
        'api_url': os.getenv('DEEPSEEK_API_URL', 'https://api.deepseek.com/v1'),
        'model': os.getenv('DEEPSEEK_MODEL', 'deepseek-chat'),
        'timeout': int(os.getenv('DEEPSEEK_TIMEOUT', 30))
    }
}

# 超时配置
TIMEOUT_CONFIG = {
    'test_case_timeout': int(os.getenv('TEST_CASE_TIMEOUT', 300)),
    'step_timeout': int(os.getenv('STEP_TIMEOUT', 60)),
    'voice_timeout': int(os.getenv('VOICE_TIMEOUT', 30)),
    'asr_timeout': int(os.getenv('ASR_TIMEOUT', 15)),
    'tts_timeout': int(os.getenv('TTS_TIMEOUT', 10))
}

# 目录配置
DIR_CONFIG = {
    'test_cases': BASE_DIR / 'data' / 'test_cases',
    'audio_input': BASE_DIR / 'data' / 'audio_files' / 'input',
    'audio_output': BASE_DIR / 'data' / 'audio_files' / 'output',
    'audio_reference': BASE_DIR / 'data' / 'audio_files' / 'reference',
    'logs': BASE_DIR / 'data' / 'logs',
    'reports': BASE_DIR / 'data' / 'reports',
    'models': BASE_DIR / 'data' / 'models'
}

# 创建必要的目录
for dir_path in DIR_CONFIG.values():
    dir_path.mkdir(parents=True, exist_ok=True)

# 测试配置
TEST_CONFIG = {
    'retry_count': int(os.getenv('RETRY_COUNT', 2)),
    'stop_on_failure': os.getenv('STOP_ON_FAILURE', 'true').lower() == 'true',
    'enable_learning': os.getenv('ENABLE_LEARNING', 'true').lower() == 'true',
    'max_concurrent': int(os.getenv('MAX_CONCURRENT', 5)),
    'save_results': os.getenv('SAVE_RESULTS', 'true').lower() == 'true'
}

# 语音配置
VOICE_CONFIG = {
    'enabled': os.getenv('VOICE_ENABLED', 'true').lower() == 'true',
    'asr_confidence_threshold': float(os.getenv('ASR_CONFIDENCE_THRESHOLD', 0.7)),
    'tts_verify_enabled': os.getenv('TTS_VERIFY_ENABLED', 'true').lower() == 'true',
    'default_voice': os.getenv('DEFAULT_VOICE', 'xiaoyun'),
    'sample_rate': int(os.getenv('SAMPLE_RATE', 16000)),
    'channels': int(os.getenv('CHANNELS', 1)),
    'chunk_size': int(os.getenv('CHUNK_SIZE', 640))
}