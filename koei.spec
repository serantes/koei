#
# spec file for package koei
#
# Copyright (c) 2026 Ignacio Serantes
# License: GPL-3.0-or-later
#

# Build only for the default Python flavor (avoid duplicate installs per Python version)
%define pythons python3
# Only the openSUSE: projects do this on their own. In the others, the dates of
# the modules would not match their bytecode, and Python would not use it
%global source_date_epoch_from_changelog Y

Name:           koei
Version:        0.3.0
Release:        1
Summary:        Desktop player for Apple Music subscribers
# The Japanese dictionary of the lyrics is IPADIC, which has its own license
License:        GPL-3.0-or-later AND NAIST-2003
URL:            https://github.com/serantes/koei
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

# --- PYTHON BUILD DEPENDENCIES (from pyproject.toml) ---
BuildRequires:  python-rpm-macros
BuildRequires:  python3-base >= 3.12
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools >= 77
BuildRequires:  python3-wheel
# msgfmt, with which setup.py compiles the translations
BuildRequires:  gettext-tools

# --- TEST DEPENDENCIES ---
# dbus-daemon, for the private bus of some tests
BuildRequires:  dbus-1-daemon
BuildRequires:  lmdb
BuildRequires:  python3-dbus-python
BuildRequires:  python3-pyside6 >= 6.8
BuildRequires:  python3-pytest
BuildRequires:  python3-pytest-qt

# System and desktop integration utilities
BuildRequires:  fdupes
# Owns /usr/share/icons/hicolor/*/apps, where the icons go
BuildRequires:  hicolor-icon-theme

# --- RUNTIME DEPENDENCIES ---
Requires:       hicolor-icon-theme
# Brings liblmdb, which Koei loads: the name of its package has the version
Requires:       lmdb
Requires:       python3-dbus-python
Requires:       python3-pyside6 >= 6.8

%description
Koei is a desktop player for Apple Music subscribers. It has its own window for
the library, the searches, the queue and the lyrics, while the official web
player does the playback in a hidden page.

It needs the Widevine library, which is not free software and is not included:
Koei uses the one installed by Google Chrome, Chromium or Firefox.

Koei is an independent project. It is not affiliated with, authorized or
endorsed by Apple Inc.

%prep
%autosetup -p1

%build
%pyproject_wheel

%install
# The wheel also carries the menu entry and the icons
%pyproject_install

# Remove duplicated files using hardlinks
%fdupes %{buildroot}%{python3_sitelib}

%check
# Test the installed copy, not the one in src
export PYTHONPATH=%{buildroot}%{python3_sitelib}
export PYTHONDONTWRITEBYTECODE=1
export QT_QPA_PLATFORM=offscreen
# Chromium cannot create its sandbox in every build environment
export QTWEBENGINE_DISABLE_SANDBOX=1
# The build service leaves Mesa out, and Chromium aborts if there is no EGL
export QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu
python3 -m pytest -p no:cacheprovider -o pythonpath=

%files
%license LICENSE src/koei/lyrics/dictionary/COPYING
%doc README.md CHANGELOG.md
%{_bindir}/koei
%{python3_sitelib}/koei/
%{python3_sitelib}/koei-*-info/
%{_datadir}/applications/koei.desktop
%{_datadir}/icons/hicolor/*/apps/koei.*

%changelog
* Fri Jan 01 2027 Ignacio Serantes <kde@aynoa.net> - 0.3.0
- Initial package.
