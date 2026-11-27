# A live recording of the real tool. Run from the repo root:  vhs docs/demo.tape
# It makes docs/assets/demo.gif and docs/assets/demo-poster.png.
# The model endpoint is local: vLLM serving Qwen/Qwen2.5-7B-Instruct-AWQ on 127.0.0.1:8000.
Output docs/assets/demo.gif

Set Shell "bash"
Set Theme "Catppuccin Mocha"
Set FontSize 16
Set Width 1200
Set Height 820
Set Padding 24
Set TypingSpeed 40ms
Set Framerate 20
Set LoopOffset 0

# Hidden setup: point the tool at the local endpoint, then one short request so the
# first visible call does not pay the model's warm-up. The page is fetched live.
Hide
Type "export PS1='\[\e[32m\]❯\[\e[0m\] ' PS2='  '" Enter
Type "export LLM_BASE_URL=http://127.0.0.1:8000/v1 LLM_MODEL=Qwen/Qwen2.5-7B-Instruct-AWQ" Enter
Type `curl -s $LLM_BASE_URL/chat/completions -H 'Content-Type: application/json' -d '{"model":"'$LLM_MODEL'","messages":[{"role":"user","content":"Say ok."}],"max_tokens":4}' > /dev/null` Enter
Type "clear" Enter
Show

Sleep 800ms
Type `python3 extract.py https://nginx.org/en/docs/beginners_guide.html \`
Enter
Type `  "How do you stop nginx and wait for the worker processes to finish serving current requests?"`
Sleep 600ms
Enter

# The run is over when the prompt returns.
Wait@120s /❯$/
Sleep 1s
Screenshot docs/assets/demo-poster.png
Sleep 4s

# The same question, machine format.
Ctrl+L
Sleep 500ms
Type `python3 extract.py https://nginx.org/en/docs/beginners_guide.html \`
Enter
Type `  "How do you stop nginx and wait for the worker processes to finish serving current requests?" --json | head -20`
Sleep 600ms
Enter
Wait@120s /❯$/
Sleep 5s
