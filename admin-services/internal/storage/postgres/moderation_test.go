package postgres

import (
	"context"
	"errors"
	"new_prog/internal/domain"
	"reflect"
	"testing"
	"time"
)

func setStatus(t *testing.T, repository *Repository, articleID int, status string) {
	t.Helper()
	if _, err := repository.pool.Exec(
		context.Background(), "UPDATE articles SET status = $1 WHERE id = $2", status, articleID,
	); err != nil {
		t.Fatalf("failed to set status: %v", err)
	}
}

func pendingArticle(t *testing.T, repository *Repository, email, username string) int {
	t.Helper()
	id, _ := createTestArticle(t, repository, email, username, time.Now())
	setStatus(t, repository, id, domain.StatusPending)
	return id
}

func validModerationUpdate() domain.ModerationUpdate {
	return domain.ModerationUpdate{
		Title:      "Правка заголовка",
		Preview:    "Новое краткое описание статьи",
		Content:    "Исправленный основной текст статьи.",
		Tags:       []string{"сон", "режим"},
		Difficulty: "medium",
	}
}

func TestListModeration_ReturnsOnlyRequestedStatus(t *testing.T) {
	repository := setupTest(t)
	pendingID := pendingArticle(t, repository, "pending@mail.com", "pending_user")
	createTestArticle(t, repository, "published@mail.com", "published_user", time.Now())

	articles, err := repository.ListModeration(context.Background(), domain.StatusPending)
	if err != nil {
		t.Fatalf("ListModeration() error: %v", err)
	}

	if len(articles) != 1 || articles[0].Id != pendingID {
		t.Fatalf("articles = %+v, expected only article %d", articles, pendingID)
	}
	if articles[0].Author != "pending_user" || articles[0].Tags == nil {
		t.Fatalf("unexpected author/tags: %+v", articles[0])
	}
}

func TestGetModeration_ReturnsNotFoundForMissingArticle(t *testing.T) {
	repository := setupTest(t)

	_, err := repository.GetModeration(context.Background(), 999)

	if !errors.Is(err, domain.ErrRowsNotFound) {
		t.Fatalf("error = %v, expected %v", err, domain.ErrRowsNotFound)
	}
}

func TestUpdateModeration_SavesFieldsAndTags(t *testing.T) {
	repository := setupTest(t)
	id := pendingArticle(t, repository, "u@mail.com", "u_user")
	update := validModerationUpdate()

	if err := repository.UpdateModeration(context.Background(), id, update); err != nil {
		t.Fatalf("UpdateModeration() error: %v", err)
	}

	article, err := repository.GetModeration(context.Background(), id)
	if err != nil {
		t.Fatal(err)
	}
	if article.Title != update.Title || article.Preview != update.Preview ||
		article.Content != update.Content || article.Difficulty != "medium" ||
		!reflect.DeepEqual(article.Tags, update.Tags) {
		t.Fatalf("article = %+v, expected update %+v", article, update)
	}
}

func TestUpdateModeration_DoesNotTouchPublishedArticle(t *testing.T) {
	repository := setupTest(t)
	id, _ := createTestArticle(t, repository, "pub@mail.com", "pub_user", time.Now())

	err := repository.UpdateModeration(context.Background(), id, validModerationUpdate())

	if !errors.Is(err, domain.ErrRowsNotFound) {
		t.Fatalf("error = %v, expected %v", err, domain.ErrRowsNotFound)
	}
}

func TestPublish_RequiresDifficulty(t *testing.T) {
	repository := setupTest(t)
	id := pendingArticle(t, repository, "d@mail.com", "d_user")

	err := repository.Publish(context.Background(), id)

	if !errors.Is(err, domain.ErrDifficultyRequired) {
		t.Fatalf("error = %v, expected %v", err, domain.ErrDifficultyRequired)
	}
	article, _ := repository.GetModeration(context.Background(), id)
	if article.Status != domain.StatusPending {
		t.Fatalf("status = %q, expected it to stay pending", article.Status)
	}
}

func TestPublish_PublishesArticleWithDifficulty(t *testing.T) {
	repository := setupTest(t)
	id := pendingArticle(t, repository, "p@mail.com", "p_user")
	if err := repository.UpdateModeration(context.Background(), id, validModerationUpdate()); err != nil {
		t.Fatal(err)
	}

	if err := repository.Publish(context.Background(), id); err != nil {
		t.Fatalf("Publish() error: %v", err)
	}

	article, _ := repository.GetModeration(context.Background(), id)
	if article.Status != domain.StatusPublished {
		t.Fatalf("status = %q, expected %q", article.Status, domain.StatusPublished)
	}
	if err := repository.Publish(context.Background(), id); !errors.Is(err, domain.ErrRowsNotFound) {
		t.Fatalf("second Publish() error = %v, expected %v", err, domain.ErrRowsNotFound)
	}
}

func TestReject_MarksPendingArticleRejected(t *testing.T) {
	repository := setupTest(t)
	id := pendingArticle(t, repository, "r@mail.com", "r_user")

	if err := repository.Reject(context.Background(), id); err != nil {
		t.Fatalf("Reject() error: %v", err)
	}

	article, _ := repository.GetModeration(context.Background(), id)
	if article.Status != domain.StatusRejected {
		t.Fatalf("status = %q, expected %q", article.Status, domain.StatusRejected)
	}
	if err := repository.Reject(context.Background(), id); !errors.Is(err, domain.ErrRowsNotFound) {
		t.Fatalf("second Reject() error = %v, expected %v", err, domain.ErrRowsNotFound)
	}
}
