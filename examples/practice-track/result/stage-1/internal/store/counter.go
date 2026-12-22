// Package store holds the one number the service shares between all clients.
package store

import "sync"

// Counter is an integer that is safe for concurrent use. Its zero value is 0.
type Counter struct {
	mu    sync.Mutex
	value int64
}

// Value returns the current number without changing it.
func (c *Counter) Value() int64 {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.value
}

// Increment adds exactly 1 and returns the new number.
func (c *Counter) Increment() int64 {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.value++
	return c.value
}

// Set replaces the number.
func (c *Counter) Set(value int64) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.value = value
}
