#!/usr/bin/env python3
"""Print what the USB stack can see (run this and send the output if the box is not found)."""
import abox_write
print(abox_write.diagnose())
