package api

import (
	"encoding/json"
	"errors"
	"io"
)

const (
	maxBody = 1 << 20 // bytes read from any request body

	minSeed = 0
	maxSeed = 1_000_000 // limits reset fixtures only, not increments
)

var errSeed = errors.New(`body must be {"value": <integer from 0 to 1000000>}`)

// seedValue reads a reset body. A body it rejects leaves the counter alone.
func seedValue(body io.Reader) (int64, error) {
	raw, err := io.ReadAll(body)
	if err != nil {
		return 0, errSeed
	}
	var fixture struct {
		Value *int64 `json:"value"`
	}
	if err := json.Unmarshal(raw, &fixture); err != nil || fixture.Value == nil {
		return 0, errSeed
	}
	if *fixture.Value < minSeed || *fixture.Value > maxSeed {
		return 0, errSeed
	}
	return *fixture.Value, nil
}
