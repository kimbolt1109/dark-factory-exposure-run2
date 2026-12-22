package api

import (
	"io"
	"net/http"

	"counter/internal/store"
)

type status struct {
	Status string `json:"status"`
}

type current struct {
	Value int64 `json:"value"`
}

func health(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, status{Status: "ok"})
}

func read(counter *store.Counter) http.HandlerFunc {
	return func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, current{Value: counter.Value()})
	}
}

// increment ignores the body, which may be empty or {}. It is still consumed
// so that the connection can be reused for the next request.
func increment(counter *store.Counter) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, http.MaxBytesReader(w, r.Body, maxBody))
		writeJSON(w, http.StatusOK, current{Value: counter.Increment()})
	}
}

// reset replaces the number before it answers, so the next read sees it.
func reset(counter *store.Counter) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		value, err := seedValue(http.MaxBytesReader(w, r.Body, maxBody))
		if err != nil {
			writeError(w, http.StatusBadRequest, err)
			return
		}
		counter.Set(value)
		w.WriteHeader(http.StatusNoContent)
	}
}
