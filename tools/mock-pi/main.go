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
	"errors"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"sync"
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

	// Reader goroutine: surfaces server-initiated close frames (e.g. 1008
	// "no active session") that would otherwise only show up as an opaque
	// OS-level write error a few frames later.
	var (
		closeMu  sync.Mutex
		closeErr error
	)
	readerDone := make(chan struct{})
	go func() {
		defer close(readerDone)
		for {
			if _, _, err := conn.Read(ctx); err != nil {
				closeMu.Lock()
				closeErr = err
				closeMu.Unlock()
				return
			}
		}
	}()

	for i := 1; i <= *count; i++ {
		if err := wsjson.Write(ctx, conn, incrementMsg{Type: "increment"}); err != nil {
			// Give the reader a brief moment to surface the close frame —
			// on Windows the write often errors before the reader has
			// returned with the structured close reason.
			select {
			case <-readerDone:
			case <-time.After(200 * time.Millisecond):
			}
			closeMu.Lock()
			cerr := closeErr
			closeMu.Unlock()

			var ce websocket.CloseError
			if errors.As(cerr, &ce) {
				log.Fatalf("send %d/%d failed: server closed connection (status=%d): %s (is a detection session actually running in the UI?)",
					i, *count, ce.Code, ce.Reason)
			}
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
