#ifndef HINT_MOVIE_H
#define HINT_MOVIE_H

// Plays a small movie from the mod file into the texture mm3d/ui/movie
bool HintMovie_Open(const char* path);
// Shows the next picture. False at the end
bool HintMovie_Next();
void HintMovie_Close();

#endif // HINT_MOVIE_H
