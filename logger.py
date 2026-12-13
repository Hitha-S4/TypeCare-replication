import logging

try:
    import colorlog
    log_formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S",
        log_colors={
            'DEBUG': 'cyan',
            'INFO': 'green',
            'WARNING': 'yellow',
            'ERROR': 'red',
            'CRITICAL': 'bold_red'
        }
    )
except ImportError:
    log_formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S"
    )

# 콘솔 핸들러 설정
console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)

# 로거 설정
logger = logging.getLogger("my_logger")
logger.addHandler(console_handler)
logger.setLevel(logging.DEBUG)