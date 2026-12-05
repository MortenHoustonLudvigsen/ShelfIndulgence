#!/bin/bash
# Screenshot key pages with headless Chrome. Usage: shots.sh [site_dir] [out_dir]
S=${1:-/workspace/library/site}; O=${2:-/workspace/library/site_shots}; mkdir -p "$O"
shot(){ timeout 60 google-chrome --headless=new --no-sandbox --disable-gpu --hide-scrollbars --virtual-time-budget=4000 --window-size=$2 --screenshot="$O/$1" "file://$S/$3" >/dev/null 2>&1; echo "$1 $?"; }
shot recommendations-desktop.png 1280,6400 index.html
shot genre-military-sf-desktop.png 1280,2600 genre-military-sf.html
shot author-mccaffrey-desktop.png 1280,1900 authors/anne-mccaffrey.html
shot pern-desktop.png 1280,5200 series/anne-mccaffrey/dragonriders-of-pern.html
shot eob-desktop.png 1280,2600 series/terry-mixon/the-empire-of-bones-saga.html
shot recommendations-phone.png 412,7200 index.html
shot genre-military-sf-phone.png 412,2400 genre-military-sf.html
shot author-mccaffrey-phone.png 412,2000 authors/anne-mccaffrey.html
shot pern-phone.png 412,3600 series/anne-mccaffrey/dragonriders-of-pern.html
shot recommendations-new-authors-desktop.png 1280,2800 index.html#new-authors
shot recommendations-new-authors-phone.png 412,3200 index.html#new-authors
shot archive-desktop.png 1280,3600 archive.html
shot archive-phone.png 412,4000 archive.html
