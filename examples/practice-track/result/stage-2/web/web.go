// Package web serves the one page and its assets, all compiled into the program.
package web

import (
	"embed"
	"net/http"
	"strconv"
)

//go:embed index.html style.css app.js
var files embed.FS

// The page may load from this service only; data: covers its empty icon.
const policy = "default-src 'self'; img-src data:"

// Register adds the page at / and its two assets to the mux.
func Register(mux *http.ServeMux) {
	mux.HandleFunc("GET /{$}", asset("index.html", "text/html; charset=utf-8"))
	mux.HandleFunc("GET /style.css", asset("style.css", "text/css; charset=utf-8"))
	mux.HandleFunc("GET /app.js", asset("app.js", "text/javascript; charset=utf-8"))
}

func asset(name, contentType string) http.HandlerFunc {
	content, err := files.ReadFile(name)
	if err != nil {
		panic(err) // the file is embedded at build time
	}
	length := strconv.Itoa(len(content))
	return func(w http.ResponseWriter, _ *http.Request) {
		header := w.Header()
		header.Set("Content-Type", contentType)
		header.Set("Content-Length", length)
		header.Set("Content-Security-Policy", policy)
		header.Set("Cache-Control", "no-cache")
		_, _ = w.Write(content)
	}
}
