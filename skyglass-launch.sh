#!/bin/sh
# Linux start-up for the AppImage. Velopack starts Skyglass (linux_launcher.c), which runs this,
# and this runs the real app, Skyglass-app.
# An AppImage unpacks every library it loads on each start, which is slow; a plain folder isn't.
# So the app gets copied out once per version to ~/.local/share/Skyglass/app and runs from there,
# next to everything else the app saves.
# The AppImage file stays the installed app: Velopack still updates it, and a new one gets a new copy.

here="$(dirname "$(readlink -f "$0")")"

# not started from an AppImage (plain build folder): nothing to copy
if [ -z "$APPIMAGE" ] || [ -z "$APPDIR" ]; then
    exec "$here/Skyglass-app" "$@"
fi

cache="${XDG_DATA_HOME:-$HOME/.local/share}/Skyglass/app"
# v1.1.4 kept its copy in ~/.cache/Skyglass: not needed any more
rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/Skyglass"
# size + time of the AppImage file: changes whenever Velopack swaps in a new version
stamp="$(stat -c %s-%Y "$APPIMAGE" 2>/dev/null)"
copy="$cache/$stamp"

if [ -n "$stamp" ] && [ ! -x "$copy/usr/bin/Skyglass-app" ]; then
    # old versions and half-done copies go first, then a fresh copy under a temporary name.
    # Velopack wants the app inside a usr/bin folder, same as in the AppImage
    rm -rf "$cache"
    if mkdir -p "$copy.part/usr" && cp -a "$here" "$copy.part/usr/bin" && mv "$copy.part" "$copy"; then
        :
    else
        rm -rf "$copy.part"
    fi
fi

if [ -n "$stamp" ] && [ -x "$copy/usr/bin/Skyglass-app" ]; then
    exec "$copy/usr/bin/Skyglass-app" "$@"
fi
# copy failed (disk full, no home folder): run from the AppImage like before
exec "$here/Skyglass-app" "$@"
