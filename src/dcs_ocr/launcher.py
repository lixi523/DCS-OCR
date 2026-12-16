from dcs_ocr.__main__ import configure_logging
from dcs_ocr.ui import main


def run():
    configure_logging()
    main()


if __name__ == "__main__":
    run()
