#!/usr/bin/env python3
'''Run the HoverEdit automated tests.

Each test module runs in its own Python process (the glue simulation
installs fake GTK modules, which must not leak into the other tests).

Usage:
	ZIM_SOURCE=/path/to/zim-desktop-wiki python3 tests/run_tests.py
	python3 tests/run_tests.py            # uses an installed "zim" package

Requirements: Python >= 3.10 with PyGObject ("gi") for the tests that
use Zim. The GTK 3 typelib is NOT required. Tests needing Zim are
skipped (and reported) when Zim cannot be imported.
'''

import os
import re
import sys
import time
import platform
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))

MODULES = [
	('test_blocks', 'Stable block IDs and Zim parser boundaries'),
	('test_prefs', 'Preferences and geometry (pure Python)'),
	('test_history', 'Preview history (pure Python)'),
	('test_controller', 'Interaction state machine (pure Python, fake clock)'),
	('test_resolver', 'Link classification and resolution (real Zim)'),
	('test_storage', 'Saving, conflicts, recovery, rename/delete (real Zim)'),
	('test_session_sim', 'Glue simulation: real Zim storage + plugin loading, fake GTK'),
]


def main():
	print('HoverEdit test run - %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
	print('Python %s on %s' % (platform.python_version(), platform.platform()))
	print('ZIM_SOURCE=%s' % os.environ.get('ZIM_SOURCE', '(not set, using installed zim)'))
	totals = {'ran': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
	ok = True
	for module, title in MODULES:
		t0 = time.time()
		proc = subprocess.run(
			[sys.executable, '-m', 'unittest', '-v', module],
			cwd=HERE, capture_output=True, text=True,
		)
		out = proc.stderr + proc.stdout
		ran = re.search(r'^Ran (\d+) test', out, re.M)
		n = int(ran.group(1)) if ran else 0
		fails = sum(int(x) for x in re.findall(r'failures=(\d+)', out))
		errors = sum(int(x) for x in re.findall(r'errors=(\d+)', out))
		skipped = sum(int(x) for x in re.findall(r'skipped=(\d+)', out))
		totals['ran'] += n
		totals['failures'] += fails
		totals['errors'] += errors
		totals['skipped'] += skipped
		status = 'OK' if proc.returncode == 0 else 'FAILED'
		ok = ok and proc.returncode == 0
		print('\n== %s: %s' % (module, title))
		print('   %s - %i tests, %i failures, %i errors, %i skipped (%.1f s)' % (
			status, n, fails, errors, skipped, time.time() - t0))
		for line in out.splitlines():
			if line.strip().startswith(('PERF', 'MEM', 'INFO')) or ' ... skipped' in line:
				print('   ' + line.strip())
			if proc.returncode != 0 and (line.startswith(('FAIL:', 'ERROR:')) or 'Error' in line):
				print('   ' + line)
	print('\nTOTAL: %(ran)i tests, %(failures)i failures, %(errors)i errors, %(skipped)i skipped' % totals)
	return 0 if ok else 1


if __name__ == '__main__':
	sys.exit(main())
