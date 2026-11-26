package service

import (
	"context"
	"errors"
	"new_prog/internal/domain"
	"reflect"
	"strings"
	"testing"
)

type moderationRepositoryStub struct {
	listStatus string
	updated    *domain.ModerationUpdate
	err        error
}

func (m *moderationRepositoryStub) ListModeration(ctx context.Context, status string) ([]domain.ModerationArticle, error) {
	m.listStatus = status
	return nil, m.err
}

func (m *moderationRepositoryStub) GetModeration(ctx context.Context, id int) (domain.ModerationArticle, error) {
	return domain.ModerationArticle{Id: id}, m.err
}

func (m *moderationRepositoryStub) UpdateModeration(ctx context.Context, id int, update domain.ModerationUpdate) error {
	m.updated = &update
	return m.err
}

func (m *moderationRepositoryStub) Publish(ctx context.Context, id int) error { return m.err }
func (m *moderationRepositoryStub) Reject(ctx context.Context, id int) error  { return m.err }

func validUpdate() domain.ModerationUpdate {
	return domain.ModerationUpdate{
		Title:      "Режим сна",
		Preview:    "Короткое описание статьи про сон",
		Content:    "Достаточно длинный текст статьи про режим сна.",
		Difficulty: "easy",
		Tags:       []string{"сон"},
	}
}

func TestModerationList_DefaultsToPending(t *testing.T) {
	repository := &moderationRepositoryStub{}
	service := NewModerationService(repository)

	if _, err := service.List(context.Background(), ""); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if repository.listStatus != domain.StatusPending {
		t.Fatalf("status = %q, expected %q", repository.listStatus, domain.StatusPending)
	}
}

func TestModerationList_RejectsUnknownStatus(t *testing.T) {
	service := NewModerationService(&moderationRepositoryStub{})

	_, err := service.List(context.Background(), "draft")

	if !errors.Is(err, domain.ErrInvalidInput) {
		t.Fatalf("error = %v, expected %v", err, domain.ErrInvalidInput)
	}
}

func TestModerationUpdate_RejectsInvalidFields(t *testing.T) {
	cases := map[string]func(*domain.ModerationUpdate){
		"short title":    func(u *domain.ModerationUpdate) { u.Title = "ab" },
		"short preview":  func(u *domain.ModerationUpdate) { u.Preview = "коротко" },
		"long preview":   func(u *domain.ModerationUpdate) { u.Preview = strings.Repeat("я", 301) },
		"short content":  func(u *domain.ModerationUpdate) { u.Content = "мало" },
		"bad difficulty": func(u *domain.ModerationUpdate) { u.Difficulty = "extreme" },
	}
	for name, mutate := range cases {
		t.Run(name, func(t *testing.T) {
			repository := &moderationRepositoryStub{}
			service := NewModerationService(repository)
			update := validUpdate()
			mutate(&update)

			err := service.Update(context.Background(), 1, update)

			if !errors.Is(err, domain.ErrInvalidInput) {
				t.Fatalf("error = %v, expected %v", err, domain.ErrInvalidInput)
			}
			if repository.updated != nil {
				t.Fatal("repository was called with invalid input")
			}
		})
	}
}

func TestModerationUpdate_AllowsEmptyDifficultyAndNormalizesTags(t *testing.T) {
	repository := &moderationRepositoryStub{}
	service := NewModerationService(repository)
	update := validUpdate()
	update.Difficulty = ""
	update.Tags = []string{" сон ", "Сон", "", "режим  дня", "a", "b", "c", "d", "e"}

	if err := service.Update(context.Background(), 1, update); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	expected := []string{"сон", "режим дня", "a", "b", "c"}
	if !reflect.DeepEqual(repository.updated.Tags, expected) {
		t.Fatalf("tags = %v, expected %v", repository.updated.Tags, expected)
	}
}
