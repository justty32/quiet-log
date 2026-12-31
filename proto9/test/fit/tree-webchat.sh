# tree-webchat.sh: webchat (default conf) and webchat-feat (rm, model, effort, hook on), both with no page and no browser.
webchat() {   # webchat NAME FEATURES
  mkdir -p "$W/src/$1/webchat"
  ln -s "$H/bin/aos-webchat" "$W/src/$1/.exec"
  printf '{"port": 0, "features": %s}\n' "$2" >"$W/src/$1/webchat/conf.json"
  start "$1" --log log "$W/src/$1"
  up "$1" webchat status
}
webchat webchat '[]'
webchat webchat-feat '["rm", "model", "effort", "hook"]'
must webchat-feat sh -c '[ "$(aos req "$1" webchat features | cut -f1 | grep -cxE "rm|model|effort|hook")" -eq 4 ]' x "$P/webchat-feat"
