# Third-party licences

real-fast-filmlab is MIT-licensed (see [LICENSE](LICENSE)). It does not ship any of the libraries below: the installer lets uv download them from PyPI onto your machine, in the versions fixed in `constraints.txt`. This page lists their licences, including the native libraries that their binary packages (wheels) carry inside.

It is an overview, not legal advice. Every statement comes from the metadata and licence files inside the packages themselves, read from the wheels for CPython 3.12 on macOS (arm64, x86_64), Windows (x86_64) and Linux (x86_64). Where a wheel carries a library that its own licence files do not name, this page says so instead of naming a licence.

## Python packages

| Package | Version | Licence (package metadata) |
|---|---|---|
| annotated-doc | 0.0.4 | MIT |
| annotated-types | 0.7.0 | MIT |
| click | 8.3.3 | BSD-3-Clause |
| colorama (Windows only) | 0.4.6 | BSD-3-Clause |
| imagecodecs | 2026.8.16 | BSD-3-Clause |
| markdown-it-py | 4.2.0 | MIT |
| mdurl | 0.1.2 | MIT |
| numpy | 2.4.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| opencv-python-headless | 5.0.0.93 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| platformdirs | 4.9.6 | MIT |
| pydantic | 2.13.4 | MIT |
| pydantic-core | 2.46.4 | MIT |
| pygments | 2.20.0 | BSD-2-Clause |
| rawpy | 0.27.0 | MIT |
| rich | 15.0.0 | MIT |
| shellingham | 1.5.4 | ISC |
| tifffile | 2026.5.2 | BSD-3-Clause |
| typer | 0.25.1 | MIT |
| typing-extensions | 4.15.0 | PSF-2.0 |
| typing-inspection | 0.4.2 | MIT |
| watchdog | 6.0.0 | Apache-2.0 |

exiftool (optional, set up by the installer as a separate program) is free software under the same terms as Perl (Perl Artistic License or GPL, as its README states).

## Libraries inside the wheels

### rawpy

All platforms carry LibRaw 0.22 (`LICENSE.LibRaw` in the wheel: GNU LGPL 2.1). The package metadata states that LibRaw's GPL2 and GPL3 demosaic packs are not included. Also inside, not named in the wheel's licence files: JasPer, libjpeg and Little CMS (macOS, Linux), libgomp (Linux), the Microsoft OpenMP runtime, zlib and libjpeg-turbo (Windows).

### opencv-python-headless

The wheel's `LICENSE-3RD-PARTY.txt` is the same on all platforms; what is inside differs:

| Platform | Inside the wheel | Copyleft parts |
|---|---|---|
| macOS arm64 | FFmpeg 7.1.1 with libx264, libx265, librubberband and libvidstab, and about 90 further libraries from a Homebrew build (GnuTLS, Nettle, GMP, OpenSSL, libaom, dav1d, libvpx, OpenEXR, JPEG XL and others) | **This FFmpeg build is GPL version 3 or later** (its own licence string and build options `--enable-gpl --enable-version3 --enable-libx264 --enable-libx265 --enable-librubberband --enable-libvidstab`). The wheel's licence file describes FFmpeg as LGPL 2.1 and does not name x264, x265, Rubber Band or vid.stab. Named there as LGPL: GnuTLS, Nettle, libbluray, LAME, libsoxr, libtasn1, p11-kit, gettext's libintl (2.1), GMP, libidn2, libunistring (3); as MPL 2.0: libsrt |
| macOS x86_64 | libavif, libaom, dav1d, OpenEXR, Imath, libdeflate, OpenJPH and libvmaf; no FFmpeg | none found |
| Linux x86_64 | FFmpeg 8.1.1 (LGPL 2.1 or later by its own licence string), libvpx, libaom, libavif, libpng, OpenSSL 1.1.1, OpenBLAS; also libdrm, libgfortran and libquadmath, which the licence file does not name | FFmpeg (LGPL) |
| Windows x86_64 | one FFmpeg DLL (LGPL 2.1 or later by its own licence string) with libvpx and libaom; Intel IPP ICV (Intel Simplified Software License) | FFmpeg (LGPL) |

real-fast-filmlab uses OpenCV for image operations only and never calls its video functions; the FFmpeg libraries are loaded with the module all the same.

### pillow

The wheel's `LICENSE` names every bundled library: libjpeg-turbo, libpng, libtiff, libwebp, OpenJPEG, Little CMS, FreeType, HarfBuzz, Raqm, libavif with libaom and dav1d, libyuv, Brotli, zlib-ng, liblzma, Zstandard, bzip2 and libxcb/libXau. All are under permissive licences; FreeType offers a choice between the FreeType License and GPL version 2.

### numpy

| Platform | Inside the wheel |
|---|---|
| macOS | no bundled libraries (the system's Accelerate framework is used) |
| Linux x86_64 | OpenBLAS (BSD-3-Clause), LAPACK (BSD-3-Clause-Open-MPI), libgfortran (GPL-3.0-or-later WITH GCC-exception-3.1), libquadmath (LGPL-2.1-or-later) |
| Windows x86_64 | OpenBLAS and LAPACK as above, with the GCC runtime linked in (GPL-3.0-or-later WITH GCC-exception-3.1); the Microsoft C++ runtime, not named in the licence file |

### imagecodecs

About 50 compression libraries (libaom, libavif, Blosc, Brotli, CharLS, libdeflate, giflib, libjpeg-turbo, JPEG XR, JPEG XL, Little CMS, LERC, LZ4, liblzma, OpenEXR, OpenJPEG, libpng, Snappy, libtiff, libwebp, zlib, ZFP, Zstandard and others). The wheel carries one licence file per library in `imagecodecs/licenses/`; none of them is a GPL, LGPL or MPL text. On Linux libgomp is inside and not named.

### pydantic-core and watchdog

pydantic-core is one compiled Rust module; its bill of materials in the wheel lists 103 crates under MIT, Apache-2.0 and similar permissive licences. watchdog carries no third-party library.
