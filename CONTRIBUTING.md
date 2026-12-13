# Building and testing

Use Python 3.10 or later. Run these commands from the repository root.

```sh
python3 tools/check.py
python3 tools/build.py
cd dist
sha256sum --check SHA256SUMS.txt
```

The fast tests exercise slide parsing, outline ranges, controller behaviour, preview history and preferences. Deliberate exceptions in the HoverEdit failure tests can appear in the output. Check the final test summaries and exit status. The builder reads the plugin versions from their entry points, compiles each Python module and reopens every ZIP to verify its contents. Use a clean checkout. Only files reviewed for distribution belong in the demo folders.

## Integration tests

The GTK tests need Zim Desktop Wiki, GTK 3, PyGObject, Xvfb, XTest, xauth and the dependencies of the Zim Equation Editor. Use a disposable notebook and isolated X display. The GUI scripts send keyboard and pointer events. Never set their isolated-display flags on your desktop.

```sh
export ZIM_SOURCE=/path/to/zim-0.76.3
export ZIMFOLD_SOURCE="$PWD/ZimFold/zimfold"
export HOVEREDIT_SOURCE="$PWD/HoverEdit"
export SLIDES_ZIP="$(find "$PWD/dist" -name 'ZimSlides-*-plugin-only.zip' -print -quit)"
python3 HoverEdit/tests/run_tests.py
for suite in typography theme layout panels outline presentation
do
  xvfb-run -a -s '-screen 0 1600x1000x24' env HOVEREDIT_ISOLATED_XVFB=1 ZIMFOLD_ISOLATED_XVFB=1 \
    python3 "ZimSlides/tests/${suite}_x11.py" || exit 1
done
```

For the standalone ZimFold harness, HOVEREDIT_SOURCE points one level deeper. For example, run `xvfb-run -a env HOVEREDIT_SOURCE="$PWD/HoverEdit/hoveredit" python3 ZimFold/tests/branches.py`. Some older regression scripts exercise specific historical versions. Re-run relevant checks before modifying the plugin interfaces.

## Publishing

Review the release notes, plugin versions, demo data, licences and tests. Update RELEASE.md and the README. A push changing VERSION on the main branch of the designated repository triggers the release workflow. The same workflow can be started from the Actions tab. It builds and publishes a new prerelease with five downloads and checksums. Existing tags and releases are left intact. If a run fails, inspect the logs and any draft before retrying. Use a fresh version for changed public files. Other pushes do not publish. No personal token is stored in this repository.
