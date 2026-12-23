@echo off
REM ---- keep-window-open guard: relaunch inside cmd /k so errors stay visible ----
if not "%~1"=="__run__" (
    cmd /k ""%~f0" __run__"
    exit /b
)
setlocal enabledelayedexpansion
pushd "%~dp0"
title ARDY Local Installation (Aero-Ex Low-VRAM Fork)
echo ============================================
echo   ARDY Local Installer (Windows)
echo   NVIDIA ARDY - Interactive Motion Generation
echo   Low-VRAM Fork (6GB+) by Aero-Ex
echo   PixelArtistry install pack
echo ============================================
echo.

REM --------------------------------------------------
REM Step 1/9: Check prerequisites (Python + Git)
REM --------------------------------------------------
echo [1/9] Checking prerequisites...

where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ and add it to PATH.
    echo        https://www.python.org/downloads/
    goto :fail
)
where git >nul 2>&1
if errorlevel 1 (
    echo ERROR: Git not found. Install Git and add it to PATH.
    echo        https://git-scm.com/download/win
    goto :fail
)

set "PYTHON_VERSION="
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set "PYTHON_VERSION=%%v"
if not defined PYTHON_VERSION (
    echo ERROR: Could not read Python version.
    goto :fail
)
set "PY_MAJOR="
set "PY_MINOR="
for /f "tokens=1,2 delims=." %%a in ("%PYTHON_VERSION%") do (
    set "PY_MAJOR=%%a"
    set "PY_MINOR=%%b"
)
echo   Python version: %PYTHON_VERSION%
if not defined PY_MAJOR goto :py_ver_fail
if not defined PY_MINOR goto :py_ver_fail
if %PY_MAJOR% LSS 3 goto :py_too_old
if %PY_MAJOR%==3 if %PY_MINOR% LSS 10 goto :py_too_old
if %PY_MAJOR%==3 if %PY_MINOR% GEQ 14 (
    echo ERROR: Python 3.14+ is not supported yet - ARDY's dependencies
    echo        ^(numpy^<2, onnx^<1.19^) have no wheels for it.
    echo        Please install Python 3.12 from https://www.python.org/downloads/
    goto :fail
)
if %PY_MAJOR%==3 if %PY_MINOR%==13 (
    echo.
    echo   NOTE: Python 3.13 works, but numpy must compile from source,
    echo   which requires Visual Studio C++ Build Tools ^(approx. 7 GB^).
    echo   RECOMMENDED: Python 3.12 - fully wheel-based, no compilers needed.
    echo.
)
set "PY_TAG=cp%PY_MAJOR%%PY_MINOR%"
echo   Wheel tag: %PY_TAG%
echo   OK
echo.
goto :step2

:py_ver_fail
echo ERROR: Could not parse Python version "%PYTHON_VERSION%".
goto :fail

:py_too_old
echo ERROR: Python 3.10 or newer is required. Found %PYTHON_VERSION%.
goto :fail

REM --------------------------------------------------
REM Step 2/9: Detect CUDA version via nvidia-smi
REM --------------------------------------------------
:step2
echo [2/9] Detecting NVIDIA GPU / CUDA version...

REM Hidden test mode for clean-machine testing (e.g. Windows Sandbox,
REM which has no NVIDIA driver): run  set ARDY_CPU_TEST=1  first.
REM Installs CPU-only PyTorch and skips all GPU checks. NOT for real use.
if "%ARDY_CPU_TEST%"=="1" (
    echo   *** CPU TEST MODE - skipping GPU detection ***
    set "TORCH_CUDA=cpu"
    goto :cuda_done
)

where nvidia-smi >nul 2>&1
if errorlevel 1 (
    echo ERROR: nvidia-smi not found. Is an NVIDIA GPU + driver installed?
    echo        ARDY requires an NVIDIA GPU with 6GB+ VRAM.
    goto :fail
)

set "CUDA_VERSION="
for /f "tokens=9" %%c in ('nvidia-smi 2^>nul ^| findstr /C:"CUDA Version"') do set "CUDA_VERSION=%%c"
if not defined CUDA_VERSION goto :cuda_ask

set "CUDA_MAJOR="
set "CUDA_MINOR="
for /f "tokens=1,2 delims=." %%a in ("%CUDA_VERSION%") do (
    set "CUDA_MAJOR=%%a"
    set "CUDA_MINOR=%%b"
)
if not defined CUDA_MAJOR goto :cuda_ask
if not defined CUDA_MINOR set "CUDA_MINOR=0"

echo   Driver CUDA version: %CUDA_VERSION%
set "TORCH_CUDA="
if %CUDA_MAJOR% GEQ 13 set "TORCH_CUDA=cu130"
if not defined TORCH_CUDA if %CUDA_MAJOR%==12 if %CUDA_MINOR% GEQ 8 set "TORCH_CUDA=cu128"
if not defined TORCH_CUDA if %CUDA_MAJOR%==12 set "TORCH_CUDA=cu126"
if not defined TORCH_CUDA (
    echo ERROR: Driver too old ^(CUDA %CUDA_VERSION%^). Update your NVIDIA driver first.
    goto :fail
)
goto :cuda_done

:cuda_ask
echo   Could not auto-detect the CUDA version from nvidia-smi.
choice /C 123 /M "  Pick PyTorch build: [1] cu126  [2] cu128 (RTX 50 series)  [3] cu130"
if errorlevel 3 set "TORCH_CUDA=cu130"
if "%TORCH_CUDA%"=="" if errorlevel 2 set "TORCH_CUDA=cu128"
if "%TORCH_CUDA%"=="" set "TORCH_CUDA=cu126"

:cuda_done
echo   Selected PyTorch build: %TORCH_CUDA%
echo   OK
echo.

REM --------------------------------------------------
REM Step 3/9: Create virtual environment
REM --------------------------------------------------
echo [3/9] Creating virtual environment...

if exist "venv\Scripts\activate.bat" (
    echo   Existing venv found - reusing it.
) else (
    python -m venv venv
)
if not exist "venv\Scripts\activate.bat" (
    echo ERROR: Failed to create venv.
    goto :fail
)
call venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
echo   OK
echo.

REM --------------------------------------------------
REM Step 4/9: Install PyTorch (matching CUDA build)
REM --------------------------------------------------
echo [4/9] Installing PyTorch (%TORCH_CUDA%)... this can take a while.

pip install torch torchvision --index-url https://download.pytorch.org/whl/%TORCH_CUDA%
if errorlevel 1 (
    echo ERROR: PyTorch install failed.
    goto :fail
)

if "%ARDY_CPU_TEST%"=="1" (
    python -c "import torch; print('  Torch', torch.__version__, '- CPU test mode')"
) else (
    python -c "import torch; assert torch.cuda.is_available(), 'CUDA not available'; print('  Torch', torch.__version__, '- CUDA OK -', torch.cuda.get_device_name(0))"
)
if errorlevel 1 (
    echo ERROR: PyTorch verification failed. Check your driver.
    goto :fail
)
echo.

REM --------------------------------------------------
REM Step 5/9: Prebuilt motion-correction wheel
REM Official prebuilt wheels by Aero-Ex - installing
REM this SKIPS the C++ compile step, so most users
REM never need Visual Studio Build Tools.
REM --------------------------------------------------
echo [5/9] Installing prebuilt motion-correction wheel (by Aero-Ex)...

set "MC_WHEEL_OK=0"
set "MC_URL=https://github.com/Aero-Ex/kimodo/releases/download/v1.0.0/motion_correction-1.0.0-%PY_TAG%-%PY_TAG%-win_amd64.whl"
pip install "%MC_URL%"
if errorlevel 1 goto :mc_wheel_missing
set "MC_WHEEL_OK=1"
echo   Prebuilt wheel installed - no C++ compiler needed. OK
echo.
goto :step6

:mc_wheel_missing
echo.
echo   No prebuilt wheel available for %PY_TAG% ^(or download failed^).
echo   Falling back to compiling from source - this needs
echo   Visual Studio C++ Build Tools.
echo.
echo   Checking for Build Tools...
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VCTOOLS_FOUND=0"
if not exist "%VSWHERE%" goto :vc_missing
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2^>nul`) do set "VCTOOLS_FOUND=1"
if "%VCTOOLS_FOUND%"=="1" (
    echo   C++ Build Tools found - source build will work. OK
    echo.
    pip install cmake ninja
    goto :step6
)

:vc_missing
echo   C++ Build Tools NOT found.
choice /C YN /M "  Install Visual Studio Build Tools now via winget (approx. 7 GB)"
if errorlevel 2 goto :vc_skip

echo   Installing Build Tools... this takes a while. Admin prompt expected.
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
echo.
echo   IMPORTANT: Now close this window, restart your terminal
echo   (a full PC restart is safest), and run this installer again.
pause
goto :end

:vc_skip
echo.
echo   Skipping. NOTE: The install may fail at Step 7.
echo   Manual download: https://visualstudio.microsoft.com/visual-cpp-build-tools/
echo   Select the "Desktop development with C++" workload.
echo.

REM --------------------------------------------------
REM Step 6/9: Clone the Aero-Ex ARDY fork
REM --------------------------------------------------
:step6
echo [6/9] Cloning ARDY (Aero-Ex low-VRAM fork)...

if exist "ardy\.git" (
    echo   ardy folder already exists - pulling latest instead.
    pushd ardy
    git pull
    popd
) else (
    git clone https://github.com/Aero-Ex/ardy
)
if not exist "ardy\setup.py" (
    echo ERROR: git clone failed or repo incomplete. Check your internet connection.
    goto :fail
)
echo   OK
echo.

REM --------------------------------------------------
REM Step 7/9: Install ARDY + demo + low-VRAM extras
REM [all] = demo + TensorRT (fork owner's recommended
REM install). TensorRT needs driver >= 525 and access
REM to pypi.nvidia.com - if it fails, we automatically
REM fall back to [demo] (use torch.compile instead).
REM --------------------------------------------------
echo [7/9] Installing ARDY...

cd ardy
pip install -e ".[all]"
if not errorlevel 1 goto :ardy_trt_ok

echo.
echo   Full install with TensorRT failed - falling back to [demo]
echo   ^(you can still use torch.compile acceleration in the demo^).
echo.
pip install -e ".[demo]"
if errorlevel 1 goto :ardy_fail
set "TRT_INSTALLED=0"
goto :ardy_bnb

:ardy_trt_ok
set "TRT_INSTALLED=1"

:ardy_bnb
cd ..
echo   OK
echo.
goto :step8

:ardy_fail
echo.
echo ERROR: ARDY install failed.
if "%MC_WHEEL_OK%"=="1" (
    echo   The prebuilt wheel was installed, so this is NOT a compiler issue.
    echo   Scroll up to find the actual pip error and report it.
) else (
    echo   Most common cause: missing C++ Build Tools ^(see Step 5^).
    echo   Install them, restart the terminal, and run this script again.
)
cd ..
goto :fail

REM --------------------------------------------------
REM Step 8/9: bitsandbytes + viser web client build
REM The demo UI (viser) needs a one-time web client
REM build with Node.js. The bundled sandbox (nodeenv)
REM is broken on Windows, so we use system Node.js
REM and build the client NOW instead of at first launch.
REM --------------------------------------------------
:step8
echo [8/9] Installing bitsandbytes + building the viser web client...

pip install bitsandbytes
if errorlevel 1 (
    echo ERROR: bitsandbytes install failed.
    goto :fail
)

REM Pin onnx to 1.18.0: onnx 1.19+ needs ml_dtypes 0.5+, which conflicts
REM with ARDY's numpy<2 pin on Python 3.13. The mismatch breaks the
REM TensorRT ONNX export at model load (ml_dtypes has no float4_e2m1fn).
REM onnx 1.18.0 has no such dependency and works with numpy 1.26.
pip install "onnx==1.18.0"

echo   Checking for Node.js ^(needed once to build the demo UI^)...
where node >nul 2>&1
if not errorlevel 1 goto :node_ok

echo   Node.js not found.
choice /C YN /M "  Install Node.js LTS now via winget (small, approx. 50 MB)"
if errorlevel 2 (
    echo.
    echo   Skipping. NOTE: the demo UI cannot build without Node.js.
    echo   Install it later from https://nodejs.org and run start_ardy.bat
    echo.
    goto :step9
)
winget install --id OpenJS.NodeJS.LTS -e
echo.
echo   IMPORTANT: Node.js was just installed. Close this window,
echo   open a NEW terminal, and run this installer again to finish
echo   the demo UI build ^(everything else is already done^).
pause
goto :end

:node_ok
for /f "delims=" %%n in ('node --version 2^>nul') do echo   Node.js %%n found. OK

REM Build the viser web client DIRECTLY with system npm.
REM Viser's own autobuild always uses a sandboxed nodeenv
REM whose npm is broken on Windows (WinError 193), so we
REM run the same two npm commands ourselves. Once the
REM build exists, viser skips its autobuild forever.
set "VISER_CLIENT=venv\Lib\site-packages\viser\client"
if not exist "%VISER_CLIENT%\package.json" (
    echo   WARNING: viser client folder not found - skipping UI build.
    echo   The demo may try ^(and fail^) to build it at first launch.
    goto :step9
)
if exist "%VISER_CLIENT%\build\index.html" (
    echo   Viser client already built. OK
    echo.
    goto :step9
)
pushd "%VISER_CLIENT%"
if exist ".nodeenv" (
    echo   Removing broken viser .nodeenv sandbox...
    rmdir /s /q ".nodeenv"
)
echo   Building viser web client with system npm ^(one-time, a few minutes^)...
call npm install --legacy-peer-deps
if errorlevel 1 goto :viser_build_fail
REM Use vite directly instead of "npm run build" (= tsc && vite build):
REM the tsc type-check fails on upstream code with current TypeScript,
REM but vite compiles the client fine without it.
call npx vite build
if errorlevel 1 goto :viser_build_fail
popd
echo   Viser client built. OK
echo.
goto :step9

:viser_build_fail
popd
echo.
echo   WARNING: viser client build failed. Everything else is installed.
echo   Scroll up for the npm error, then retry manually:
echo     cd venv\Lib\site-packages\viser\client
echo     npm install --legacy-peer-deps
echo     npx vite build
echo.

:step9

REM --------------------------------------------------
REM Step 9/9: Done
REM --------------------------------------------------
echo [9/9] Finishing up...
echo.
echo ============================================
echo   Installation complete
echo.
echo   To launch ARDY, run: start_ardy.bat
echo   Then open http://localhost:2333 in your browser.
echo.
echo   Notes:
echo   - Model checkpoints + NF4 text encoder download
echo     automatically on first run - be patient
echo   - 6GB cards: keep the --offload flag enabled
echo     ^(start_ardy.bat uses it by default^)
if "%TRT_INSTALLED%"=="1" (
    echo   - TensorRT installed: the first model load compiles
    echo     TRT engines and can take a few minutes.
    echo     This only happens once per model.
) else (
    echo   - TensorRT was skipped: in the demo's Model tab,
    echo     set Acceleration Mode to torch.compile instead.
)
echo ============================================
goto :end

:fail
echo.
echo Installation stopped. Fix the issue above and run the installer again.

:end
echo.
echo (You can close this window now, or type exit)
