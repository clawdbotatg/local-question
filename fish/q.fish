function q --description 'Ask a quick question to a smart local AI (web search + url fetch + shell)'
  if test (count $argv) -eq 0
    set_color FF5722
    echo "Usage: q <your question — no quotes needed>"
    set_color normal
    echo ""
    echo "It runs on a local model (qwen3.5:35b-a3b) that can search the web,"
    echo "fetch pages, and run shell commands when a question needs it."
    echo ""
    echo "Examples:"
    echo "  q what time is it in spain"
    echo "  q what is the latest version of node"
    echo "  q how much disk space do i have left"
    return 1
  end

  set -l question (string join " " $argv)

  set_color 8BC34A
  echo "🤖 q: $question"
  set_color normal

  ~/.config/fish/q-web/venv/bin/python ~/.config/fish/q-web/qweb.py $argv
end
