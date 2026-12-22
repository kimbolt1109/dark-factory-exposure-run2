package api

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"

	"counter/internal/store"
)

func start(t *testing.T) *httptest.Server {
	t.Helper()
	server := httptest.NewServer(New(new(store.Counter)))
	t.Cleanup(server.Close)
	return server
}

func expect(t *testing.T, server *httptest.Server, method, path, body string, code int, want string) {
	t.Helper()
	request, err := http.NewRequest(method, server.URL+path, strings.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	response, err := server.Client().Do(request)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	got, err := io.ReadAll(response.Body)
	if err != nil {
		t.Fatal(err)
	}
	if response.StatusCode != code || string(got) != want {
		t.Fatalf("%s %s %q: got %d %q, want %d %q", method, path, body, response.StatusCode, got, code, want)
	}
	if want != "" && response.Header.Get("Content-Type") != "application/json" {
		t.Fatalf("%s %s: content type %q", method, path, response.Header.Get("Content-Type"))
	}
}

func TestEndpoints(t *testing.T) {
	server := start(t)
	expect(t, server, "GET", "/health", "", 200, `{"status":"ok"}`)
	expect(t, server, "GET", "/counter", "", 200, `{"value":0}`)
	expect(t, server, "POST", "/counter/increment", "", 200, `{"value":1}`)
	expect(t, server, "POST", "/_test/reset", `{"value":7}`, 204, "")
	expect(t, server, "POST", "/counter/increment", "{}", 200, `{"value":8}`)
	expect(t, server, "POST", "/counter/increment", "", 200, `{"value":9}`)
	expect(t, server, "GET", "/counter", "", 200, `{"value":9}`)
}

func TestIncrementPassesSeedCap(t *testing.T) {
	server := start(t)
	expect(t, server, "POST", "/_test/reset", `{"value":1000000}`, 204, "")
	expect(t, server, "POST", "/counter/increment", "", 200, `{"value":1000001}`)
}

func TestRejectedResetKeepsValue(t *testing.T) {
	server := start(t)
	expect(t, server, "POST", "/_test/reset", `{"value":5}`, 204, "")
	refusal := `{"error":"body must be {\"value\": \u003cinteger from 0 to 1000000\u003e}"}`
	for _, body := range []string{"", "{}", "[]", `{"value":null}`, `{"value":"7"}`, `{"value":1.5}`,
		`{"value":-1}`, `{"value":1000001}`, `{"value":7}x`} {
		expect(t, server, "POST", "/_test/reset", body, 400, refusal)
	}
	expect(t, server, "GET", "/counter", "", 200, `{"value":5}`)
}

func TestConcurrentIncrementsAreAllCounted(t *testing.T) {
	counter := new(store.Counter)
	handler := New(counter)
	var wait sync.WaitGroup
	for range 1000 {
		wait.Add(1)
		go func() {
			defer wait.Done()
			handler.ServeHTTP(httptest.NewRecorder(), httptest.NewRequest("POST", "/counter/increment", nil))
		}()
	}
	wait.Wait()
	if got := counter.Value(); got != 1000 {
		t.Fatalf("value = %d, want 1000", got)
	}
}
