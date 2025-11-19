
branch := `git rev-parse --abbrev-ref HEAD`
commit-and-push: make-commitmsg push


make-commitmsg:
  git diff --staged | sgpt --role gitcommit | tee /tmp/.commitmsg 
  git commit -F /tmp/.commitmsg

push: 
  git push origin {{branch}}

sphinx-live:
  uv run sphinx-apidoc -f -o docs/source wspy
  # uv run sphinx-autobuild -b doctest docs/source docs/build/html --watch wspy --open-browser
  uv run sphinx-autobuild  docs/source docs/build/html --watch wspy --open-browser
