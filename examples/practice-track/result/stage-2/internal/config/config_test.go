package config

import "testing"

func TestAddress(t *testing.T) {
	for port, want := range map[string]string{"": "0.0.0.0:8080", "9123": "0.0.0.0:9123"} {
		if got := Address(port); got != want {
			t.Errorf("Address(%q) = %q, want %q", port, got, want)
		}
	}
}
