// The optional Linux service embeds the same files as the PS5 build.
package main

import (
	"embed"
	"log"
	"net/http"
	"time"

	"ps5-ai-agent/internal/desktop"
)

//go:embed web/* skills/*/SKILL.md
var assets embed.FS

//go:embed VERSION
var version string

func main() {
	handler, err := desktop.NewHandler(assets, version)
	if err != nil {
		log.Fatal(err)
	}
	server := http.Server{Addr: "127.0.0.1:3010", Handler: handler, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 20 * time.Second, WriteTimeout: 75 * time.Second}
	log.Print("Open http://127.0.0.1:3010")
	log.Fatal(server.ListenAndServe())
}
