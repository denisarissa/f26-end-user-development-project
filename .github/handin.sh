#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
if ! git rev-parse --verify -q HEAD >/dev/null; then
  echo "Get the repository with git clone. The ZIP download from GitHub does not work here."
  exit 1
fi

pdf=${1:-}
if [ -n "$pdf" ] && [ ! -f "$pdf" ]; then
  echo "Cannot find $pdf"
  exit 1
fi
if [ -z "$pdf" ] && ! command -v latexmk >/dev/null; then
  echo "LaTeX is not installed. Download the PDF from inscrive, then run:"
  echo "  bash .github/handin.sh path/to/article.pdf"
  exit 1
fi
if [ -n "$(git status --porcelain)" ]; then
  echo "Note: changes that are not committed are left out."
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p dist

echo "Using $(git log -1 --format='%h %s')"
if [ -z "$pdf" ]; then
  echo "Building the article"
  git archive HEAD | tar -x -C "$work"
  if ! (cd "$work" && latexmk -pdf -interaction=nonstopmode acmmanuscript.tex >build.txt 2>&1); then
    grep -A3 '^!' "$work/build.txt" || tail -20 "$work/build.txt"
    echo "The article did not compile."
    exit 1
  fi
  if grep -q undefined "$work/acmmanuscript.log"; then
    echo "Check: the article has undefined references or citations."
  fi
  pdf="$work/acmmanuscript.pdf"
fi

cp "$pdf" dist/1-article.pdf
git archive --format=zip -o dist/2-latex-project.zip HEAD -- . ':!src' ':!video' ':!.github' ':!.gitignore'
git archive --format=zip -o dist/3-source-code.zip HEAD:src
git show HEAD:video/mail-E-demo.mp4 > dist/4-video-demo.mp4
git show HEAD:.github/handin.md > dist/README.md

ls -lh dist
echo "Files 1 to 4 are in the dist folder. File 5 is on Google Drive, see dist/README.md."
