package desktop

import (
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
)

var api = server{assets: os.DirFS("../..")}.api

type stubTransport func(*http.Request) (*http.Response, error)

func (f stubTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestProviderAdapters(t *testing.T) {
	old := client.Transport
	defer func() { client.Transport = old }()
	for provider, base := range endpoints {
		for _, action := range []string{"models", "edit"} {
			t.Run(provider+"/"+action, func(t *testing.T) {
				client.Transport = stubTransport(func(r *http.Request) (*http.Response, error) {
					suffix := "/models"
					response := `{"data":[{"id":"test-id"}]}`
					if action == "edit" {
						suffix = "/chat/completions"
						response = `{"choices":[{"finish_reason":"stop","message":{"content":"edited"}}]}`
						if provider == "Claude" {
							suffix = "/messages"
							response = `{"stop_reason":"end_turn","content":[{"type":"text","text":"edited"}]}`
						}
					}
					if r.URL.String() != base+suffix {
						t.Fatal(r.URL)
					}
					if provider == "Claude" && r.Header.Get("x-api-key") != "sample" {
						t.Fatal("missing key")
					}
					if provider != "Claude" && r.Header.Get("Authorization") != "Bearer sample" {
						t.Fatal("missing bearer")
					}
					return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(response)), Header: http.Header{}}, nil
				})
				req := httptest.NewRequest("POST", "http://127.0.0.1:3010/api/"+action, strings.NewReader(`{"provider":"`+provider+`","key":"sample","model":"demo","instruction":"edit","content":"old"}`))
				req.Header.Set("Origin", "http://127.0.0.1:3010")
				req.Header.Set("Content-Type", "application/json")
				out := httptest.NewRecorder()
				api(out, req)
				want := "test-id"
				if action == "edit" {
					want = "edited"
				}
				if out.Code != 200 || !strings.Contains(out.Body.String(), want) {
					t.Fatal(out.Code, out.Body.String())
				}
			})
		}
	}
}

func TestRejectForeignOrigin(t *testing.T) {
	req := httptest.NewRequest("POST", "http://127.0.0.1:3010/api/edit", nil)
	req.Header.Set("Origin", "https://example.org")
	out := httptest.NewRecorder()
	api(out, req)
	if out.Code != 403 {
		t.Fatal(out.Code)
	}
}

func TestSelectedPS5Skills(t *testing.T) {
	old := client.Transport
	defer func() { client.Transport = old }()
	for _, skill := range []string{"ps5-app-localization", "ps5-storage-inventory", "unknown"} {
		t.Run(skill, func(t *testing.T) {
			client.Transport = stubTransport(func(r *http.Request) (*http.Response, error) {
				b, err := io.ReadAll(r.Body)
				if err != nil || !strings.Contains(string(b), "name: "+skill) {
					t.Fatal("missing selected skill instructions")
				}
				return &http.Response{StatusCode: 200, Header: http.Header{}, Body: io.NopCloser(strings.NewReader(`{"choices":[{"finish_reason":"stop","message":{"content":"draft"}}]}`))}, nil
			})
			req := httptest.NewRequest("POST", "http://127.0.0.1:3010/api/edit", strings.NewReader(`{"provider":"DeepSeek","model":"test","key":"sample","content":"source","skill":"`+skill+`"}`))
			req.Header.Set("Origin", "http://127.0.0.1:3010")
			req.Header.Set("Content-Type", "application/json")
			out := httptest.NewRecorder()
			api(out, req)
			want := 200
			if skill == "unknown" {
				want = 400
			}
			if out.Code != want {
				t.Fatal(out.Code, out.Body.String())
			}
		})
	}
}
