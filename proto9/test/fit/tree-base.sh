# tree-base.sh: home, the installed $AOS_HOME as a path; base, base/req and base/ext are tried on the objects of the core.
obj home "$H"
must root sh -c 'aos req "$1" help | grep -q "^status" && [ -f "$1/meta.json" ]' x "$R"      # what base/decl may skip is there
