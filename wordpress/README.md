# WordPress copy of the homepage

`qgis-drainage-tools-wordpress.html` is the [QGIS Drainage Tools homepage](https://bhudus.github.io/QGIS_Tools/)
rebuilt for the Illinois Drainage Guide on publish.illinois.edu. It has the same cards,
in classic HTML with inline styles, because WordPress strips `<style>` and scripts from page content.

**Don't edit this file by hand.** It is rebuilt from `index.html` by
`.github/scripts/build_wordpress.py` every time the *Release downloads* workflow runs
after a push to main. Download links point to the latest releases, the same as on the homepage.

## Updating the WordPress page

1. Open [the raw file](https://raw.githubusercontent.com/Bhudus/QGIS_Tools/main/wordpress/qgis-drainage-tools-wordpress.html),
   select all and copy.
2. In WordPress, edit the QGIS Drainage Tools page and switch to the **Code editor**
   (⋮ menu → Code editor, or Ctrl+Shift+Alt+M).
3. Select all, paste, and click **Update**.

To build it yourself: `python3 .github/scripts/build_wordpress.py`
