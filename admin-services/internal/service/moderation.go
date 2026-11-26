package service

import (
	"context"
	"new_prog/internal/domain"
	"strings"
	"unicode/utf8"
)

const (
	maxTags      = 5
	maxTagLength = 24
)

var validDifficulties = map[string]bool{"easy": true, "medium": true, "hard": true}

type ModerationRepository interface {
	ListModeration(context.Context, string) ([]domain.ModerationArticle, error)
	GetModeration(context.Context, int) (domain.ModerationArticle, error)
	UpdateModeration(context.Context, int, domain.ModerationUpdate) error
	Publish(context.Context, int) error
	Reject(context.Context, int) error
}

type ModerationService struct {
	repository ModerationRepository
}

func NewModerationService(repository ModerationRepository) *ModerationService {
	return &ModerationService{repository: repository}
}

func (s *ModerationService) List(ctx context.Context, status string) ([]domain.ModerationArticle, error) {
	if status == "" {
		status = domain.StatusPending
	}
	switch status {
	case domain.StatusPending, domain.StatusRejected, domain.StatusPublished:
	default:
		return nil, domain.ErrInvalidInput
	}
	return s.repository.ListModeration(ctx, status)
}

func (s *ModerationService) Get(ctx context.Context, id int) (domain.ModerationArticle, error) {
	return s.repository.GetModeration(ctx, id)
}

// Update проверяет и сохраняет правки модератора.
func (s *ModerationService) Update(ctx context.Context, id int, update domain.ModerationUpdate) error {
	update.Title = strings.TrimSpace(update.Title)
	update.Preview = strings.TrimSpace(update.Preview)
	update.Content = strings.TrimSpace(update.Content)

	if n := utf8.RuneCountInString(update.Title); n < 3 || n > 200 {
		return domain.ErrInvalidInput
	}
	if n := utf8.RuneCountInString(update.Preview); n < 10 || n > 300 {
		return domain.ErrInvalidInput
	}
	if n := utf8.RuneCountInString(update.Content); n < 10 || n > 10000 {
		return domain.ErrInvalidInput
	}
	if update.Difficulty != "" && !validDifficulties[update.Difficulty] {
		return domain.ErrInvalidInput
	}
	update.Tags = normalizeTags(update.Tags)
	return s.repository.UpdateModeration(ctx, id, update)
}

func (s *ModerationService) Publish(ctx context.Context, id int) error {
	return s.repository.Publish(ctx, id)
}

func (s *ModerationService) Reject(ctx context.Context, id int) error {
	return s.repository.Reject(ctx, id)
}

func normalizeTags(raw []string) []string {
	tags := make([]string, 0, maxTags)
	seen := make(map[string]bool)
	for _, tag := range raw {
		tag = strings.Join(strings.Fields(tag), " ")
		if runes := []rune(tag); len(runes) > maxTagLength {
			tag = string(runes[:maxTagLength])
		}
		key := strings.ToLower(tag)
		if tag == "" || seen[key] {
			continue
		}
		seen[key] = true
		tags = append(tags, tag)
		if len(tags) == maxTags {
			break
		}
	}
	return tags
}
