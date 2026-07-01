function qheard --description 'Run q on the latest voice transcript (/tmp/qtalk.txt)'
  set -l text (cat /tmp/qtalk.txt 2>/dev/null | string trim)
  if test -z "$text"
    set_color FF5722
    echo "🎙  (didn't catch anything — try again)"
    set_color normal
    return 1
  end
  q $text
end
