# VALIS Workstation Quick Start

## Windows installation

Use **64-bit Python 3.11**, Git, and a **64-bit Java 17 JDK**. In a new PowerShell window, `java -version` should report version 17. If it does not, install a Java 17 JDK and set `JAVA_HOME` to its install directory. The first setup needs internet access to install packages; some slide readers also download Java components on first use.

```powershell
git clone --depth 1 https://github.com/leonardolv/VALIS-GUI.git
cd VALIS-GUI
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1 torchvision==0.22.1
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.txt
.\.venv\Scripts\python.exe -m pip check
$env:QT_API = "pyside6"
.\.venv\Scripts\python.exe run_valis_workstation.py
```

This installs the registration engine from this checkout, the desktop GUI, a Windows libvips wheel, and the LZW decoder needed to view registered OME-TIFFs. It leaves your system Python unchanged. No PowerShell activation scripts, CUDA toolkit or separate libvips download are needed for this path. Make sure the project and temporary/output drives have several GB free.

For the reproducible two-slide smoke check, close the GUI and run:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_windows_workstation.py
```

The check opens the real window offscreen, runs the same registration worker as the app on `ihc_1.ome.tiff` and `ihc_2.ome.tiff`, confirms that both output images are readable and verifies a nonempty summary. It uses a temporary output folder and does not change your real first-run preferences. It exercises CPU rigid registration only. Add `--guided` to exercise the wizard and verify that both registered images load into the workstation’s Review viewer with their decoded pixels intact.

For other platforms, see the [VALIS installation documentation](https://valis.readthedocs.io/en/latest/) for system requirements and the [Workstation guide](README_VALIS_WORKSTATION.md) for GUI usage.

## Guided registration

Choose **Guided** in Quick Actions, or **Register a Slide Set** in the Project panel or File menu. The welcome panel also offers this action when the optional image viewer is unavailable. Start with
the loaded slides, choose a folder, or use the bundled IHC example (CPU rigid
registration). Review the settings, warnings, and output path, then select
**Register**. Repeated inputs or output filenames that would collide (including case-only differences and generated numeric suffixes) must be corrected before starting. The wizard only writes to a new folder. Cancelled or failed runs
may leave partial files marked as incomplete. On success, use the normal
Review tools to assess alignment and open the output folder.

## Reproduce the bundled IHC demo

1. Start Workstation using the Windows commands above. Choose **Guided → Use example slides**. The project name is **IHC Example**; the two included slides should appear in the list.
2. Select **Choose destination…** and choose a writable parent folder. Use a parent that does not already contain an `IHC Example` folder, or set a unique project name. The wizard never replaces an existing project.
3. Select **Next** and confirm the review lists both slides, the intended output and **Bundled example (CPU rigid)**. Select **Register**.
4. In **Review**, verify both registered layers are listed: `Registered: ihc_1.ome.tiff` and `Registered: ihc_2.ome.tiff`. Use **Blink** to compare alignment, or **Open output folder** to inspect the two registered images and the registration summary CSV.

For a repeatable, isolated Windows check that also verifies the loaded layer pixels, run:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_windows_workstation.py --guided
```

This offscreen check exercises the two sample slides in CPU rigid mode. It is not a GPU, non-rigid registration, or interactive viewer test.

## Basic workflow

### Step 1: Open Slides

1. Click **File → Open Slide Folder**
2. Select folder with your slide images (.tif, .svs, .png, etc.)
3. Slides appear in left panel

### Step 2: Configure (Optional)

In the **Properties** panel (right):
- **Project name:** Give it a name
- **Align slides (rigid)** and **Fix tissue warping (non-rigid)**: keep both ticked for best results
- Hover any setting for a plain-language explanation
- Leave other settings at defaults

### Step 3: Run Registration

1. Click **File → Run Registration** (greyed out until at least 2 slides are loaded; hover it to see why)
2. Wait 5-30 minutes (progress bar shows status)
3. When done, registered slides appear in the viewer

### Step 4: Review Results

- **Napari Viewer (center):** See your registered slides
- **Layers panel (right tab):** Control visibility/opacity
- **Tools → Blink:** Compare slides side-by-side

---

## 🎯 Common Tasks

### Compare Two Registered Slides

1. **Tools → Blink**
2. Select slides A and B
3. Click **Start Blink** or use the **Blend** slider

### View Registration Quality

1. **Tools → Analysis Plot** - See error graph
2. **Tools → Quality Report** - See detailed metrics table

### Export Results

Registered slides are automatically saved to:
```
output/<project_name>/registered/
```

Files are in OME-TIFF format, readable by:
- QuPath
- ImageJ/Fiji
- Python (tifffile, scikit-image)
- MATLAB

---

## ⚠️ Troubleshooting Quick Fixes

| Problem | Quick Fix |
|---------|----------|
| "Napari not available" | `pip install --upgrade napari[all]` |
| "SimpleElastix not found" | Use rigid-only registration (still works!) |
| Out of memory | Reduce "Working resolution" to 1024 |
| Slow performance | Uncheck "Non-rigid registration" |
| App won't start on Windows | Run `.\.venv\Scripts\python.exe -m pip check` and confirm you used 64-bit Python 3.11. |

---

## 📖 Need More Help?

- **Full Manual:** [VALIS-GUI-Manual.html](VALIS-GUI-Manual.html)
- **Step-by-step Tutorial:** [VALIS-GUI-Tutorial.html](VALIS-GUI-Tutorial.html)
- **VALIS Docs:** https://valis.readthedocs.io/
- **Report Issues:** https://github.com/leonardolv/VALIS-GUI/issues

---

## Manual example: registering the bundled IHC slides

```bash
# 1. Start app
python run_valis_workstation.py

# 2. File → Open Slide Folder
#    Navigate to: examples/example_datasets/ihc/

# 3. Set project name: "IHC_Test"

# 4. File → Run Registration

# 5. Wait ~5 minutes

# 6. Tools → Blink to compare results
```

**That's it!** You've registered your first slide series. 🎉

---

**Next Steps:**
- Read the [Full User Manual](VALIS-GUI-Manual.html) for advanced features
- Try warping annotations (Tools → Warp Annotations)
- Experiment with different parameters

Happy registering! 🔬
