// Command counter serves one shared in-memory counter, as an API and a page, over HTTP.
package main

import (
	"context"
	"errors"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"counter/internal/api"
	"counter/internal/config"
	"counter/internal/store"
)

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

func run() error {
	address := config.Address(os.Getenv("PORT"))
	listener, err := net.Listen("tcp4", address)
	if err != nil {
		return err
	}

	server := &http.Server{
		Handler:           api.New(new(store.Counter)),
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       30 * time.Second,
		IdleTimeout:       2 * time.Minute,
	}

	stop, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()

	failed := make(chan error, 1)
	go func() { failed <- server.Serve(listener) }()
	log.Printf("listening on %s", listener.Addr())

	select {
	case err := <-failed:
		return err
	case <-stop.Done():
	}

	grace, done := context.WithTimeout(context.Background(), 3*time.Second)
	defer done()
	if err := server.Shutdown(grace); err != nil && !errors.Is(err, context.DeadlineExceeded) {
		return err
	}
	return nil
}
