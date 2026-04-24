// mock-pi: a tiny WebSocket client that stands in for the Raspberry Pi
// defect sensor. Connects to /ws/pi, which auto-attaches to whichever
// detection session is currently running — no session ID needed.
//
// Usage:
//   go run . --count 5 --interval 300ms
//   go build -o mock-pi && ./mock-pi --count 10

package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
)

type incrementMsg struct {
	Type string `json:"type"`
}

func main() {
	var (
		count    = flag.Int("count", 5, "number of defects to emit")
		interval = flag.Duration("interval", 300*time.Millisecond, "delay between increments")
		host     = flag.String("host", "localhost", "backend host")
		port     = flag.Int("port", 8000, "backend port")
	)
	flag.Parse()

	url := fmt.Sprintf("ws://%s:%d/ws/pi", *host, *port)
	log.Printf("connecting to %s", url)

	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()

	conn, _, err := websocket.Dial(ctx, url, nil)
	if err != nil {
		log.Fatalf("dial failed: %v (is a detection session actually running in the UI?)", err)
	}
	defer conn.CloseNow()

	for i := 1; i <= *count; i++ {
		if err := wsjson.Write(ctx, conn, incrementMsg{Type: "increment"}); err != nil {
			log.Fatalf("send %d/%d failed: %v", i, *count, err)
		}
		log.Printf("  sent increment %d/%d", i, *count)

		if i < *count && *interval > 0 {
			select {
			case <-ctx.Done():
				log.Printf("interrupted")
				_ = conn.Close(websocket.StatusNormalClosure, "interrupted")
				return
			case <-time.After(*interval):
			}
		}
	}

	if err := conn.Close(websocket.StatusNormalClosure, "done"); err != nil {
		log.Printf("close: %v", err)
	}
	log.Printf("done")
}
