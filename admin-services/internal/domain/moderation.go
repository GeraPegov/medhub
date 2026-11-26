package domain

import (
	"errors"
	"time"
)

const (
	StatusPending   = "pending"
	StatusPublished = "published"
	StatusRejected  = "rejected"
)

var (
	ErrInvalidInput       = errors.New("invalid input")
	ErrDifficultyRequired = errors.New("difficulty is required to publish")
)

// ModerationArticle — статья в том виде, в котором её видит модератор.
type ModerationArticle struct {
	Id         int       `json:"article_id"`
	UserID     int       `json:"user_id"`
	Author     string    `json:"author"`
	Title      string    `json:"title"`
	Preview    string    `json:"preview"`
	Content    string    `json:"content"`
	Category   string    `json:"category"`
	Tags       []string  `json:"tags"`
	Difficulty string    `json:"difficulty"`
	Status     string    `json:"status"`
	Cover      string    `json:"cover"`
	CreatedAt  time.Time `json:"created_at"`
}

// ModerationUpdate — поля, которые модератор может изменить.
type ModerationUpdate struct {
	Title      string   `json:"title"`
	Preview    string   `json:"preview"`
	Content    string   `json:"content"`
	Tags       []string `json:"tags"`
	Difficulty string   `json:"difficulty"`
}
