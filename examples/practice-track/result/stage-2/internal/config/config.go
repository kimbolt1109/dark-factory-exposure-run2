// Package config turns the environment into the service settings.
package config

const defaultPort = "8080"

// Address returns the IPv4 address to listen on for the value of PORT.
// An empty value selects the default port.
func Address(port string) string {
	if port == "" {
		port = defaultPort
	}
	return "0.0.0.0:" + port
}
