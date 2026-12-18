[app]
title = Tactical Neural Matrix
# Keep package.name and package.domain exactly the same in every build. A changed package name installs as a second app,
# and an update over an installed app only works when the APK is signed with the same key (build.yml keeps that key).
package.name = tacticalneuralmatrix
package.domain = org.tdn
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
source.exclude_dirs = bin, out, tests, venv, .git, .github, .buildozer, __pycache__
version = 5.7.0

# All app modules use only the Python standard library (sqlite3 is the python-for-android recipe for the Agent Brain
# database; without it the app still runs and keeps a short in-memory window). certifi gives the phone the HTTPS certificates it needs
# to reach the broker servers. plyer needs pyjnius and android on the phone (text-to-speech).
requirements = python3,sqlite3,kivy==2.3.0,plyer,pyjnius,android,certifi

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,RECORD_AUDIO
android.api = 33
android.minapi = 21
android.ndk = 25b
android.ndk_api = 21
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False
android.wakelock = False
android.presplash_color = #010103
android.logcat_filters = *:S python:D
# filled in by the GitHub workflow so no path mismatch is possible
android.sdk_path =
android.ndk_path =

p4a.branch = v2023.09.16
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 0
bin_dir = ./bin
build_dir = ./.buildozer
