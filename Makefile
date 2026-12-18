# ubsite -- LaTeX from its sibling repos -> one queryable database -> a site.
#
# The sources are MASTERS.  Nothing here writes to them; `make paranoid` proves it.

PY      := .venv/bin/python
DB      := var/ub.db
# onnxruntime's Linux wheel reports to Microsoft unless this is in the
# environment as it loads (CLAUDE.md trap 79).  ubsite/meaning.py sets it
# itself; here for everything else a target runs, the ML environments' tools
# among them, which load the library through others (Whisper's voice detector).
export ORT_DISABLE_TELEMETRY := 1
# The ML environments: on the NVMe home, never on /Audio, never in requirements.txt.
ML      := $(HOME)/Software/ml
ALIGN   := $(ML)/venv-align/bin/python
NV      := $(ML)/venv-align/lib/python3.12/site-packages/nvidia
# GPU 0 is the 2080 Ti, 1 the 3090, in PCI order -- as nvidia-smi numbers them.
CUDA    := CUDA_DEVICE_ORDER=PCI_BUS_ID HF_HOME=$(ML)/hf \
           LD_LIBRARY_PATH=$(NV)/cublas/lib:$(NV)/cudnn/lib

.PHONY: align-venv align-transcribe align-repair align align-spotcheck embed-venv embed-fetch embed tts-venv tts-bakeoff tts-bakeoff-higgs3 tts tts-assemble tts-hear all venv lock sources vendor-check vendor-sync srt-snapshot cosmo-snapshot bible data check offline e2e test publish paranoid serve serve-bg stop accounts-prune ports geoip clean help

help:
	@sed -n 's/^## //p' Makefile

## venv          create .venv on the pinned Python and sync requirements-dev.txt
# The site's requirements.txt and, on this machine only, the tools' few more
# (requirements-dev.in): the hosts sync requirements.txt alone (deploy.sh).
# Created where it is not there or is of another Python than .python-version
# pins, and otherwise only synced, as deploy.sh does: uv refuses to create a
# venv over an existing one.  A venv is the pin's where its python links into
# uv's directory of that version, cpython-<pin>-..., or of one of its patches
# where the pin is a minor version's (trap 107).
venv:
	@pin=$$(cat .python-version); \
	case "$$(readlink $(PY))" in */cpython-$$pin-*/*|*/cpython-$$pin.*-*/*) [ -x $(PY) ] || rm -rf .venv ;; *) rm -rf .venv ;; esac; \
	[ -x $(PY) ] || { echo "a venv of Python $$pin"; uv venv --managed-python --python $$pin; }
	@uv pip sync requirements-dev.txt
	@$(PY) -c "import fastapi, uvicorn, jinja2, fontTools, playwright; print('venv ready')"

## lock          recompile requirements.txt and requirements-dev.txt from their .in files
lock:
	@uv pip compile requirements.in -o requirements.txt
	@uv pip compile requirements-dev.in -o requirements-dev.txt

## align-venv    create the aligner's venv in $(ML) (faster-whisper, CUDA libraries)
align-venv:
	@UV_CACHE_DIR=$(ML)/uv-cache uv venv -q $(ML)/venv-align --python $$(cat .python-version)
	@UV_CACHE_DIR=$(ML)/uv-cache uv pip install -q --python $(ML)/venv-align -r tools/align/requirements.in

## align-transcribe  Whisper over a reading on the 3090 -> var/align/<key>/ (resumable); VOICE=voyner for the Russian, Merritt Horn's with none
# The 3090 only.  The 2080 Ti drives the display: at batch 16 it ran out of
# memory, and at 8 it sat at 88 C (its max operating temperature is 89) with
# the fans flat out, throttled to 735 MHz -- adding a quarter to the speed.
# The script still takes several GPUs at once if ever wanted (O_EXCL locks).
# VOICE is a key of sources.toml's [audio.<key>] (tools/align/voice.py).
VOICE ?= mh
align-transcribe:
	@$(ALIGN) -m tools.align.transcribe --voice $(VOICE) --clean-locks
	@$(CUDA) CUDA_VISIBLE_DEVICES=1 $(ALIGN) -m tools.align.transcribe --voice $(VOICE) 2>&1 | tee var/align/gpu1.log
	@ls var/align/$(VOICE)/*.json | wc -l

## align-repair  re-hear, unbatched, every unit the aligner found mostly unheard; then `make align` (VOICE=; SHORT=1 for the short ones and the headings too; NEAR="161:1.8 92:0.2" for the start of those alone)
align-repair:
	@$(CUDA) CUDA_VISIBLE_DEVICES=1 $(ALIGN) -m tools.align.transcribe --voice $(VOICE) --repair $(if $(SHORT),--short) $(if $(NEAR),--near $(NEAR))

## align         cut a reading at the paragraph -> data/audio/<key>.tsv (seconds; VOICE=)
align:
	@$(PY) -m tools.align.align --voice $(VOICE)

## align-spotcheck  hear the first seconds of 300 random paragraphs: does each start where <key>.tsv says? (VOICE=; N=20000 for all; LISTS=1 for every list paragraph; REFS="2:5.5" for those alone)
align-spotcheck:
	@$(CUDA) CUDA_VISIBLE_DEVICES=1 $(ALIGN) -m tools.align.spotcheck --voice $(VOICE) $(if $(LISTS),--lists) $(N) $(if $(REFS),--refs $(REFS))

## tts-venv      create the synthetic voice's venv in $(ML) (Kokoro, torch)
tts-venv:
	@UV_CACHE_DIR=$(ML)/uv-cache uv venv -q $(ML)/venv-tts --python $$(cat .python-version)
	@UV_CACHE_DIR=$(ML)/uv-cache uv pip install -q --python $(ML)/venv-tts -r tools/tts/requirements.in

## embed-venv    create the embedder's GPU venv in $(ML) (onnxruntime-gpu, CUDA and cuDNN), anew
# Made anew each time: the runtime's GPU build and its CPU build are one
# module under two names, and installing the one over the other leaves both.
embed-venv:
	@UV_CACHE_DIR=$(ML)/uv-cache uv venv -q --clear $(ML)/venv-embed --python $$(cat .python-version)
	@UV_CACHE_DIR=$(ML)/uv-cache uv pip install -q --python $(ML)/venv-embed -r tools/embed/requirements.in

## embed-fetch   place the model Search by meaning embeds with in var/embed/bge-m3/, held to its digests
embed-fetch:
	@HF_HOME=$(ML)/hf $(PY) -m tools.embed.fetch

## tts-bakeoff   the same hard passages in each candidate voice, beside Merritt Horn -> var/tts/bakeoff/
tts-bakeoff:
	@CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HOME=$(ML)/hf \
		$(ML)/venv-tts/bin/python -m tools.tts.bakeoff

## tts-bakeoff-higgs3  0:0.1 in Higgs TTS 3, cloned from synthetic references (vLLM-Omni venv)
tts-bakeoff-higgs3:
	@CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HOME=$(ML)/hf \
		$(ML)/venv-vllm/bin/python -m tools.tts.bakeoff_higgs3

## tts           the whole book in the AI voice: make what is missing (3090, resumable), then assemble
tts:
	@CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HOME=$(ML)/hf \
		$(ML)/venv-vllm/bin/python -m tools.tts.book $(ARGS) 2>&1 | tee -a var/tts/book.log

## tts-assemble  one MP3 per section from what has been made -> var/audio/ai/, data/audio/ai*.tsv (no GPU)
tts-assemble:
	@$(ML)/venv-vllm/bin/python -m tools.tts.book --assemble $(ARGS)

## tts-hear      Whisper listens back to the listening test's clips: did each voice say the words?
tts-hear:
	@$(CUDA) CUDA_VISIBLE_DEVICES=1 $(ALIGN) -m tools.tts.hear

## sources       show the source repos a build reads and the revisions in use
sources:
	@$(PY) -m build sources

## vendor-check  re-hash the vendored copies against upstream (fails with a diff)
vendor-check:
	@$(PY) -m build vendor-check

## vendor-sync   adopt upstream changes into vendor/ -- a reviewed commit, not a build step
vendor-sync:
	@$(PY) -m build vendor-sync

## srt-snapshot  fetch the SRT Committee's page into data/srt/ -- review the diff, then commit
srt-snapshot:
	@$(PY) -m tools.srt.snapshot

## cosmo-snapshot  the chart of the personalities, from its author's repository into data/cosmology/ -- review the diff, then commit (needs Chrome)
cosmo-snapshot:
	@$(PY) -m tools.cosmo.snapshot

## bible         build var/bible.db, the KJV and the Synodal, from data/kjv/ and data/rsb/ alone
bible:
	@$(PY) -m build bible

## data          build var/ub.db from the sources
data: vendor-check
	@$(PY) -m build data

## embed         var/embed.db, Search by meaning's vectors, from var/ub.db and var/bible.db (GPU=1: on the 3090, the whole book anew)
# What has changed since the last time, on this machine's CPU, by the site's
# own environment; with GPU=1 under $(ML)/venv-embed on the 3090 (`make
# embed-venv`), which a CPU run asks for itself where too much is new.
embed:
ifdef GPU
	@CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 $(ML)/venv-embed/bin/python -m tools.embed.build --gpu
else
	@$(PY) -m tools.embed.build
endif

## check         run every gate against the built database
check:
	@$(PY) -m build check

## offline       the offline copy that Work offline keeps -> var/offline/, then every gate (needs Node)
offline:
	@$(PY) -m offline build
	@$(PY) -m offline check

## e2e           Work offline end to end in Chrome, on a fresh offline copy (tools/offline_e2e.py)
# After `make offline`, as `make check` rebuilds its oracles: a stale copy
# would test the scripts of a build before.
e2e: offline
	@$(PY) tools/offline_e2e.py

## test          unit tests, including the never-write-to-a-master guard
test:
	@# UB_VISITS=off: pages rendered by the tests are not visits.  test_visits turns it on.
	@UB_VISITS=off $(PY) -m pytest -q tests 2>/dev/null || UB_VISITS=off $(PY) -m unittest discover -s tests -q

## publish       build afresh, gate and test, and publish the build as a release of ubsite-data (~12 min)
# What a host is to install for itself (GitHub issue 19): the databases, the
# offline copy and a manifest, as tools/builds.py's head tells.  It refuses a
# tree that is not a pushed commit, and sources that are not on their remotes.
publish:
	@$(PY) -m tools.builds publish

## paranoid      prove the source trees were not modified by a build
paranoid:
	@$(PY) -m build paranoid

## geoip         fetch DB-IP's City Lite (CC BY 4.0) -> var/geoip/, for the visit counter
# Published monthly; early in a month the new one may not be up yet, so last
# month's is the fallback.  Into a temp name, then mv: a running server keeps
# its mmap of the old file.  deploy.sh ships it.
GEOIP := var/geoip/dbip-city-lite.mmdb
geoip:
	@mkdir -p var/geoip
	@for m in $$(date -u +%Y-%m) $$(date -u -d "$$(date -u +%Y-%m-15) -1 month" +%Y-%m); do \
		url=https://download.db-ip.com/free/dbip-city-lite-$$m.mmdb.gz; \
		if curl -fsS "$$url" | gunzip > $(GEOIP).tmp 2>/dev/null && [ -s $(GEOIP).tmp ]; then \
			mv $(GEOIP).tmp $(GEOIP); echo "$(GEOIP): $$m ($$(du -h $(GEOIP) | cut -f1))"; exit 0; fi; \
	done; rm -f $(GEOIP).tmp; echo "geoip: no DB-IP City Lite for this month or the last" >&2; exit 1

## clean         remove the derived database (it rebuilds in a couple of minutes)
clean:
	@rm -f $(DB) $(DB).tmp
	@find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

PORT := 8130
# HOST=0.0.0.0 to reach it from another device on the network (a phone).
HOST := 127.0.0.1
PIDFILE := var/serve.pid

# The one copy of each host's accounts that a deploy keeps here (deploy.sh,
# var/accounts/) is deleted at 29 days, since Privacy says that copies made for
# safekeeping are deleted within 30: at the next deploy, or as the dev server
# is started, whichever comes first on a machine that is on only while it is
# worked at.  The hosts' own nightly copies are theirs to delete
# (`python -m ubsite.account backup`, by each host's timer, deploy/ubsite-backup.timer).
accounts-prune:
	@find var/accounts -name 'user-*.db*' -type f -mtime +28 -delete 2>/dev/null || true

## serve         run the reader at http://$(HOST):$(PORT), in the foreground
# The quiz's board is kept with this server's own accounts (ubsite/board.py,
# var/state/user.db): nothing a test does reaches a live one.
serve: stop accounts-prune
	@$(PY) -m uvicorn ubsite.app:app \
		--host $(HOST) --port $(PORT) --reload

## serve-bg      same, in the background, recording its pid
serve-bg: stop accounts-prune
	@mkdir -p var
	@nohup $(PY) -m uvicorn ubsite.app:app \
		--host $(HOST) --port $(PORT) > var/serve.log 2>&1 & echo $$! > $(PIDFILE)
	@sleep 2; echo "serving on http://$(HOST):$(PORT)  (pid $$(cat $(PIDFILE)))"

## stop          stop the server this project started, and only that one
# By pid, never by pattern: `pkill -f "uvicorn ubsite.app"` matches the very
# shell running it, so it kills itself and leaves the server orphaned -- which
# is how four of them ended up listening at once.
stop:
	@if [ -f $(PIDFILE) ]; then kill $$(cat $(PIDFILE)) 2>/dev/null || true; fi
	@rm -f $(PIDFILE)
	@# Verify the port actually freed.  Killing the recorded pid and deleting the
	@# pidfile is not enough: if the pid was stale the process survives AND the only
	@# record of it is gone.  So fall back to whoever holds the port, on any
	@# address: `make serve` writes no pidfile, and with HOST=0.0.0.0 it listens
	@# on 0.0.0.0, which a match on 127.0.0.1 never found.
	@for i in 1 2 3 4 5; do \
		ss -Hltn "sport = :$(PORT)" 2>/dev/null | grep -q . || exit 0; sleep 1; done; \
	held=$$(ss -Hltnp "sport = :$(PORT)" 2>/dev/null \
		| grep -oE "pid=[0-9]+" | cut -d= -f2 | sort -u | tr '\n' ' '); \
	if [ -n "$$held" ]; then \
		echo "stop: $(PORT) held by $${held% }, which no pidfile records -- killing"; \
		kill $$held 2>/dev/null || true; \
		for i in 1 2 3 4 5 6 7 8 9 10; do \
			ss -Hltn "sport = :$(PORT)" 2>/dev/null | grep -q . || exit 0; sleep 1; done; \
		echo "stop: $(PORT) is still held"; exit 1; \
	fi
	@exit 0

## ports         show anything this project has left listening
ports:
	@ss -Hltnp "sport = :$(PORT)" 2>/dev/null | grep . || echo "nothing on $(PORT)"
