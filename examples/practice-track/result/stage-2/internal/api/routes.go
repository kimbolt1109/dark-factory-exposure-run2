// Package api is the HTTP surface of the counter service.
package api

import (
	"net/http"

	"counter/internal/store"
	"counter/web"
)

// New returns the handler for the page and the four endpoints, all of them public.
func New(counter *store.Counter) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", health)
	mux.HandleFunc("GET /counter", read(counter))
	mux.HandleFunc("POST /counter/increment", increment(counter))
	mux.HandleFunc("POST /_test/reset", reset(counter))
	web.Register(mux)
	return mux
}
