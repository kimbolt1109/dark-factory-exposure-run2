package web

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func get(mux *http.ServeMux, path string) *httptest.ResponseRecorder {
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, httptest.NewRequest("GET", path, nil))
	return recorder
}

func TestPageAndAssets(t *testing.T) {
	mux := http.NewServeMux()
	Register(mux)
	for path, contentType := range map[string]string{
		"/":          "text/html; charset=utf-8",
		"/style.css": "text/css; charset=utf-8",
		"/app.js":    "text/javascript; charset=utf-8",
	} {
		response := get(mux, path)
		if response.Code != 200 || response.Header().Get("Content-Type") != contentType || response.Body.Len() == 0 {
			t.Errorf("GET %s: %d %q", path, response.Code, response.Header().Get("Content-Type"))
		}
	}
	if code := get(mux, "/missing").Code; code != 404 {
		t.Errorf("GET /missing: %d, want 404", code)
	}
}

func TestEachTestIDIsOnOneElement(t *testing.T) {
	mux := http.NewServeMux()
	Register(mux)
	page := get(mux, "/").Body.String()
	for _, id := range []string{"counter-value", "increment-button"} {
		if n := strings.Count(page, `data-testid="`+id+`"`); n != 1 {
			t.Errorf("%s appears %d times", id, n)
		}
	}
}
