#!/usr/bin/env bash
# =============================================================================
# Builds the cairo / pango graphics stack from GitHub mirrors (apt is not
# reachable in this sandbox). Installs into $SYSROOT (default /home/user/.sysroot).
#
# Chain: pkgconf → zlib → libpng → expat → pcre2 → libffi → freetype
#        → fontconfig(+gperf) → glib(+gvdb) → fribidi → pixman → cairo → pango
#
# Sources used (public mirrors, reachable via codeload.github.com):
#   zlib        madler/zlib @develop            (official)
#   libpng      pnggroup/libpng @v1.6.59        (official)
#   pkgconf     pkgconf/pkgconf @main           (official)
#   expat       libexpat/libexpat @master       (official)
#   pcre2       PCRE2Project/pcre2 @main        (official)
#   libffi      PierceLBrooks/libffi_gstreamer_meson @master (gstreamer meson port)
#   freetype    freetype/freetype @master       (official)
#   fontconfig  fontconfig/fontconfig @main     (official mirror)
#   gperf       apple-oss-distributions/gperf @main (has committed configure)
#   glib        GNOME/glib @main                (official mirror)
#   gvdb        GNOME/gvdb @main                (official mirror; glib subproject)
#   fribidi     fribidi/fribidi @master         (official)
#   harfbuzz    harfbuzz/harfbuzz @main         (official)
#   pixman      sailfishos-mirror/pixman @master (fd.o mirror)
#   cairo       Krozark/libcairo @master        (fd.o cairo mirror)
#   pango       GNOME/pango @main               (official mirror)
# =============================================================================
set -euo pipefail

BUILD="${BUILD:-/home/user/build}"
SYSROOT="${SYSROOT:-/home/user/.sysroot}"
VENV="${VENV:-$(pwd)/.venv}"
mkdir -p "$BUILD" "$SYSROOT"

export PATH="$SYSROOT/bin:$VENV/bin:$PATH"
export PKG_CONFIG_PATH="$SYSROOT/lib/pkgconfig:$SYSROOT/lib/x86_64-linux-gnu/pkgconfig:$SYSROOT/lib"
# pkgconf strips -I/-L flags pointing into its own prefix; undo that:
export PKG_CONFIG_SYSTEM_INCLUDE_PATH=/nonexistent-usr-include
export PKG_CONFIG_SYSTEM_LIBRARY_PATH=/nonexistent-usr-lib

fetch() { # fetch <zipname> <codeload-url>
    [ -d "$BUILD/$1" ] && return 0
    curl -sL -o "$BUILD/$1.zip" "$2"
    unzip -q -o "$BUILD/$1.zip" -d "$BUILD"
}

cd "$BUILD"
fetch zlib-develop        "https://codeload.github.com/madler/zlib/zip/refs/heads/develop"
fetch libpng-1.6.59       "https://codeload.github.com/pnggroup/libpng/zip/refs/tags/v1.6.59"
fetch pkgconf-main        "https://codeload.github.com/pkgconf/pkgconf/zip/refs/heads/main"
fetch libexpat-master     "https://codeload.github.com/libexpat/libexpat/zip/refs/heads/master"
fetch pcre2-main          "https://codeload.github.com/PCRE2Project/pcre2/zip/refs/heads/main"
fetch libffi_gstreamer_meson-master "https://codeload.github.com/PierceLBrooks/libffi_gstreamer_meson/zip/refs/heads/master"
fetch freetype-master     "https://codeload.github.com/freetype/freetype/zip/refs/heads/master"
fetch gperf-main          "https://codeload.github.com/apple-oss-distributions/gperf/zip/refs/heads/main"
fetch fontconfig-main     "https://codeload.github.com/fontconfig/fontconfig/zip/refs/heads/main"
fetch glib-main           "https://codeload.github.com/GNOME/glib/zip/refs/heads/main"
fetch fribidi-master      "https://codeload.github.com/fribidi/fribidi/zip/refs/heads/master"
fetch harfbuzz-main       "https://codeload.github.com/harfbuzz/harfbuzz/zip/refs/heads/main"
fetch pixman-master       "https://codeload.github.com/sailfishos-mirror/pixman/zip/refs/heads/master"
fetch libcairo-master     "https://codeload.github.com/Krozark/libcairo/zip/refs/heads/master"
fetch pango-main          "https://codeload.github.com/GNOME/pango/zip/refs/heads/main"

# glib's gvdb subproject (its wrap points to gitlab.freedesktop.org — blocked)
if [ ! -d "$BUILD/glib-main/subprojects/gvdb/meson.build" ]; then
    git clone -q --depth 1 https://github.com/GNOME/gvdb.git "$BUILD/glib-main/subprojects/gvdb"
fi

# 1. pkgconf (static so it doesn't need its own shared lib on PATH)
[ -x "$SYSROOT/bin/pkgconf" ] || {
    cd "$BUILD/pkgconf-main" && rm -rf b
    meson setup b --prefix=$SYSROOT -Ddefault_library=static > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    ln -sf pkgconf "$SYSROOT/bin/pkg-config"
    echo "pkgconf done"
}

# 2. zlib + libpng (cmake)
[ -f "$SYSROOT/lib/pkgconfig/zlib.pc" ] || {
    cd "$BUILD/zlib-develop" && cmake -B b -DCMAKE_INSTALL_PREFIX=$SYSROOT -DCMAKE_BUILD_TYPE=Release > /dev/null 2>&1
    cmake --build b -j4 > /dev/null 2>&1 && cmake --install b > /dev/null 2>&1
    echo "zlib done"
}
[ -f "$SYSROOT/lib/pkgconfig/libpng16.pc" ] || {
    cd "$BUILD/libpng-1.6.59" && cmake -B b -DCMAKE_INSTALL_PREFIX=$SYSROOT -DCMAKE_BUILD_TYPE=Release \
        -DZLIB_ROOT=$SYSROOT -DCMAKE_PREFIX_PATH=$SYSROOT > /dev/null 2>&1
    cmake --build b -j4 > /dev/null 2>&1 && cmake --install b > /dev/null 2>&1
    echo "libpng done"
}

# 3. expat (cmake, installs to $SYSROOT/lib)
[ -f "$SYSROOT/lib/libexpat.so" ] || {
    cd "$BUILD/libexpat-master/expat" && cmake -B b -DEXPAT_BUILD_DOCS=OFF -DEXPAT_BUILD_EXAMPLES=OFF \
        -DEXPAT_BUILD_TESTS=OFF -DEXPAT_BUILD_TOOLS=OFF -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=$SYSROOT > /dev/null 2>&1
    cmake --build b -j4 > /dev/null 2>&1 && cmake --install b > /dev/null 2>&1
    echo "expat done"
}

# 4. pcre2 (cmake)
pkg-config --modversion libpcre2-8 > /dev/null 2>&1 || {
    cd "$BUILD/pcre2-main" && cmake -B b -DPCRE2_BUILD_PCRE2GREP=OFF -DPCRE2_BUILD_TESTS=OFF \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$SYSROOT > /dev/null 2>&1
    cmake --build b -j4 > /dev/null 2>&1 && cmake --install b > /dev/null 2>&1
    echo "pcre2 done"
}

# 5. libffi (gstreamer meson port — needs no autoconf)
pkg-config --modversion libffi > /dev/null 2>&1 || {
    cd "$BUILD/libffi_gstreamer_meson-master" && rm -rf b
    meson setup b --prefix=$SYSROOT > /dev/null && ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "libffi done"
}

# 6. freetype (SHARED + PIC — static breaks linking into libfontconfig.so)
[ -f "$SYSROOT/lib/x86_64-linux-gnu/libfreetype.so" ] || [ -f "$SYSROOT/lib/libfreetype.so" ] || {
    cd "$BUILD/freetype-master" && cmake -B b -DFT_DISABLE_ZLIB=FALSE -DFT_DISABLE_BZIP2=TRUE \
        -DFT_DISABLE_BROTLI=TRUE -DFT_DISABLE_HARFBUZZ=TRUE -DFT_DISABLE_PNG=FALSE \
        -DBUILD_SHARED_LIBS=ON -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=$SYSROOT -DCMAKE_PREFIX_PATH=$SYSROOT > /dev/null 2>&1
    cmake --build b -j4 > /dev/null 2>&1 && cmake --install b > /dev/null 2>&1
    echo "freetype done"
}

# 7. gperf (fontconfig build tool; apple dist has committed configure)
command -v gperf > /dev/null || {
    cd "$BUILD/gperf-main" && ./configure --prefix=$SYSROOT > /dev/null 2>&1
    make -j4 > /dev/null 2>&1 && make install > /dev/null 2>&1
    echo "gperf done"
}

# 8. fontconfig (meson; config paths point into $SYSROOT, fonts in /usr/share/fonts)
pkg-config --modversion fontconfig > /dev/null 2>&1 || {
    cd "$BUILD/fontconfig-main" && rm -rf b
    meson setup b --prefix=$SYSROOT -Ddoc=disabled -Ddoc-txt=disabled -Ddoc-man=disabled \
        -Ddoc-pdf=disabled -Ddoc-html=disabled -Dnls=disabled -Dtests=disabled \
        -Dtests-bwrap=disabled -Dtests-external-fonts=disabled -Dcache-build=disabled \
        -Dwoff2=disabled -Ddefault-fonts-dirs=/usr/share/fonts \
        -Dadditional-fonts-dirs=/usr/local/share/fonts -Dbaseconfig-dir=$SYSROOT/etc/fonts \
        -Dconfig-dir=$SYSROOT/etc/fonts/conf.d -Dcache-dir=$SYSROOT/var/cache/fontconfig > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "fontconfig done"
}

# 9. fribidi
pkg-config --modversion fribidi > /dev/null 2>&1 || {
    cd "$BUILD/fribidi-master" && rm -rf b
    meson setup b --prefix=$SYSROOT -Ddocs=false -Dtests=false > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "fribidi done"
}

# 10. glib (needs zlib, pcre2, libffi, gvdb subproject)
pkg-config --modversion glib-2.0 > /dev/null 2>&1 || {
    cd "$BUILD/glib-main" && rm -rf b
    meson setup b --prefix=$SYSROOT -Dtests=false -Dinstalled_tests=false -Ddocumentation=false \
        -Dman-pages=disabled -Ddtrace=disabled -Dsystemtap=disabled -Dsysprof=disabled \
        -Dselinux=disabled -Dlibmount=disabled -Dnls=disabled -Dlibelf=disabled \
        -Dintrospection=disabled -Dglib_debug=disabled -Dglib_assert=false -Dglib_checks=false > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "glib done"
}

# 11. pixman
pkg-config --modversion pixman-1 > /dev/null 2>&1 || {
    cd "$BUILD/pixman-master" && rm -rf b
    meson setup b --prefix=$SYSROOT -Dtests=disabled -Ddemos=disabled -Dgtk=disabled -Dlibpng=disabled > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "pixman done"
}

# 12. cairo (image surface + png + zlib + freetype/fontconfig backends only)
pkg-config --modversion cairo-ft > /dev/null 2>&1 || {
    cd "$BUILD/libcairo-master" && rm -rf build
    meson setup build --prefix=$SYSROOT -Ddwrite=disabled -Dfontconfig=enabled -Dfreetype=enabled \
        -Dpng=enabled -Dquartz=disabled -Dtee=disabled -Dxcb=disabled -Dxlib=disabled \
        -Dxlib-xcb=disabled -Dzlib=enabled -Dtests=disabled -Dlzo=disabled \
        -Dgtk2-utils=disabled -Dglib=disabled -Dspectre=disabled -Dgtk_doc=false > /dev/null
    ninja -C build -j4 > /dev/null && ninja -C build install > /dev/null
    echo "cairo done"
}

# 13. pango (pangocairo is what manimpango needs)
pkg-config --modversion pangocairo > /dev/null 2>&1 || {
    cd "$BUILD/pango-main" && rm -rf b
    meson setup b --prefix=$SYSROOT -Ddocumentation=false -Dgtk_doc=false -Dintrospection=disabled \
        -Dbuild-testsuite=false -Dbuild-examples=false -Dman-pages=false -Dsysprof=disabled \
        -Dlibthai=disabled -Dxft=disabled -Dfontconfig=enabled -Dcairo=enabled -Dfreetype=enabled > /dev/null
    ninja -C b -j4 > /dev/null && ninja -C b install > /dev/null
    echo "pango done"
}

echo "Graphics stack complete: $(pkg-config --modversion glib-2.0 gobject-2.0 pango pangocairo cairo pixman-1 fontconfig harfbuzz 2>/dev/null | tr '\n' ' ')"
