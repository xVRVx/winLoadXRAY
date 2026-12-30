"""Точка входа для PyInstaller: импортирует пакет и вызывает main()."""
import sys

from winloadxray.main import main

if __name__ == "__main__":
    sys.exit(main())
