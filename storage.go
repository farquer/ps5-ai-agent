package main

import (
	"encoding/json"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
)

const projectDir = "/data/homebrew/ps5-ai-agent"

var profileFiles = map[string]string{"OpenAI / Codex": "openai.json", "Claude": "claude.json", "Grok": "grok.json", "DeepSeek": "deepseek.json", "豆包 / Ark": "ark.json",
	"OpenRouter": "openrouter.json", "Qwen / DashScope": "qwen.json", "Kimi": "kimi.json", "Zhipu GLM": "zhipu.json"}

type profile struct {
	Key   string `json:"key"`
	Model string `json:"model"`
}

func profilePath(provider string) (string, error) {
	name, ok := profileFiles[provider]
	if !ok {
		return "", errors.New("unsupported provider")
	}
	root := os.Getenv("PS5_AI_AGENT_DATA_DIR")
	if root == "" {
		root = os.Getenv("PS5_AI_DATA_DIR")
	}
	if root == "" {
		root = projectDir
	}
	if !filepath.IsAbs(root) {
		return "", errors.New("absolute data directory required")
	}
	return filepath.Join(root, "providers", name), nil
}

func readProfile(path string) (profile, error) {
	var p profile
	info, err := os.Lstat(path)
	if errors.Is(err, fs.ErrNotExist) {
		return p, nil
	}
	if err != nil {
		return p, err
	}
	if !info.Mode().IsRegular() || info.Mode().Perm()&0077 != 0 {
		return p, errors.New("profile permissions")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return p, err
	}
	err = json.Unmarshal(b, &p)
	return p, err
}

func storeProfile(path string, p profile) error {
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	info, err := os.Lstat(dir)
	if err != nil {
		return err
	}
	if !info.IsDir() || info.Mode().Perm()&0077 != 0 {
		return errors.New("private directory required")
	}
	f, err := os.CreateTemp(dir, ".profile-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if err = json.NewEncoder(f).Encode(p); err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}
