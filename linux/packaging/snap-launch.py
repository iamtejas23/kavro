#!/usr/bin/python3 -I
import os
import sys
sys.dont_write_bytecode = True
snap = os.environ["SNAP"]
sys.path[:0] = [f"{snap}/lib/kavro", f"{snap}/usr/lib/python3/dist-packages", f"{snap}/gnome-platform/usr/lib/python3/dist-packages"]
from kavro.app import main  # noqa: E402
sys.exit(main())
